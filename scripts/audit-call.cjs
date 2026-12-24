// Run from the repository root with Playwright available on NODE_PATH.
// --live spends provider credits. The default stops before placing a call.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const { readFileSync } = require('node:fs');
const { accounts } = JSON.parse(readFileSync('backend/local_test_sessions.json'));
const live = process.argv.includes('--live');
const origin = 'http://localhost:8081';
const api = 'http://localhost:8000';
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const click = (p, name) => p.getByText(name, { exact: true }).first().click();
const mark = (label, data = '') => console.log(label, data);
const verify = (label, ok) => { mark(label, ok); assert.ok(ok, label); };
let stage = 'launch';
let callId;
let finished = false;
async function main() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true, args: ['--use-fake-device-for-media-stream'] });
  const pages = [];
  try {
    const [a, r] = await Promise.all(['assisted', 'regular'].map(async role => {
      const account = accounts[role];
      const p = await browser.newPage({ viewport: { width: 412, height: 880 } });
      pages.push(p);
      p.setDefaultTimeout(14000);
      p.on('pageerror', err => mark(role + ' page error', err.name));
      p.on('response', async res => {
        const url = new URL(res.url());
        if (url.origin !== api) return;
        if (url.pathname === '/calls/token' && res.ok() && res.request().method() === 'POST') {
          const body = await res.json();
          callId = body.callId;
          mark('caller grant', body.participantIdentity === 'assisted:' + accounts.assisted.id);
        }
        if (url.pathname.endsWith('/accept') && res.ok() && res.request().method() === 'POST') {
          const body = await res.json();
          mark('regular grant & dispatch', [body.participantIdentity === 'regular:' + accounts.regular.id, body.agentDispatched, res.request().timing().responseStart]);
        }
        if (res.status() >= 400) mark('API error', [res.status(), url.pathname.split('/')[1]]);
      });
      await p.addInitScript(({regular}) => {
        window.probe = { mic: 0, events: [], samples: [] };
        const Original = window.RTCPeerConnection;
        window.RTCPeerConnection = class extends Original {
          constructor(...args) {
            super(...args);
            this.addEventListener('track', e => {
              if (e.track.kind === 'audio') window.remoteTrack = e.track;
            });
          }
        };
        const decode = TextDecoder.prototype.decode;
        TextDecoder.prototype.decode = function(...args) {
          const s = decode.apply(this, args);
          if (s.startsWith('{') && s.includes('"schema_version"')) {
            try {
              const e = JSON.parse(s);
              window.probe.events.push({ time: Date.now(), type: e.type, provider: e.provider, latency: e.latency_ms,
                final: e.is_final, status: e.status, conflicts: e.warnings?.map(w => w.kind),
                text: e.type === 'transcript' ? e.text : undefined, options: e.replies?.map(x => x.text) });
            } catch {}
          }
          return s;
        };
        navigator.mediaDevices.getUserMedia = async () => {
          window.probe.mic++;
          if (!regular) throw Error('unexpected assisted mic');
          const ctx = window.ctx = new AudioContext();
          await ctx.resume();
          const dest = window.dest = ctx.createMediaStreamDestination();
          return dest.stream;
        };
      }, {regular: role === 'regular'});
      stage = 'authenticate ' + role;
      const hash = new URLSearchParams({devUserId:account.id,devToken:account.accessToken});
      await p.goto(origin + '/#' + hash, {waitUntil:'domcontentloaded',timeout:60000});
      await p.getByText('Ready for an in-app call',{exact:true}).waitFor({timeout:30000});
      mark(role + ' authenticated');
      return p;
    }));
    stage = 'search';
    await a.locator('input').first().press('Enter');
    await a.getByText('Search users',{exact:true}).first().waitFor();
    await a.locator('input').last().fill(accounts.regular.phoneNumber);
    await a.locator('input').last().press('Enter');
    await click(a,'AI call');
    stage = 'preferences';
    const fill = (name,v) => a.getByLabel(name,{exact:true}).last().fill(v);
    await fill('AI instructions','Book a dentist appointment');
    await click(a,'More preferences (optional)');
    for (const [k,v] of Object.entries({'Preferred day':'Saturday','Alternative days (comma-separated)':'Monday',
      'Unavailable days (comma-separated)':'Friday','Available after (HH:MM)':'16:00','Available before (HH:MM)':'20:00',
      'Max budget (INR)':'800','Opening draft (tap to speak)':'Good morning.','Private notes (only on this device)':'QA draft note',
      'Conversation tone':'polite','Call purpose':'Check availability','Additional context for AI':'Routine checkup'})) await fill(k,v);
    await click(a,'No advance payment: OFF');
    mark('search and brief ready');
    if (!live) return;
    stage = 'incoming';
    const start = Date.now();
    await click(a,'Start AI-assisted call');
    await r.getByLabel('Accept call').waitFor();
    mark('incoming ms', Date.now()-start);
    stage = 'accept';
    const accepted = Date.now();
    await r.getByLabel('Accept call').click();
    await a.waitForFunction(()=>window.probe.events.some(e=>e.type==='agent_ready'),null,{timeout:17000});
    await a.waitForFunction(()=>document.body.innerText.includes('Good morning.'));
    mark('opening draft in UI', true);
    stage = 'remote track';
    await r.waitForFunction(()=>window.dest && window.remoteTrack);
    const events = () => a.evaluate(()=>window.probe.events);
    const ready = (await events()).find(e=>e.type==='agent_ready');
    mark('accept to agent_ready ms',ready?.time-accepted);
    verify('URL excludes brief', !/QA|dentist|800/.test(a.url()));
    stage = 'fixture';
    await delay(800);
    const pcm = readFileSync('agent/data/fixtures/caller_en.pcm');
    const t = await r.evaluate(async data => {
      const {ctx,dest,probe} = window;
      const node = ctx.createMediaStreamSource(new MediaStream([window.remoteTrack]));
      const meter = ctx.createAnalyser();
      node.connect(meter);
      const buf = new Float32Array(meter.fftSize);
      setInterval(()=>{
        meter.getFloatTimeDomainData(buf);
        const rms = Math.sqrt(buf.reduce((s,v)=>s+v*v,0)/buf.length);
        if(rms>0.005) probe.samples.push([Date.now(),rms]);
      },20);
      const samples = new Int16Array(Uint8Array.from(atob(data),c=>c.charCodeAt(0)).buffer);
      const track = ctx.createBuffer(1,samples.length,16000);
      track.copyToChannel(Float32Array.from(samples,x=>x/32768),0);
      const src = ctx.createBufferSource();
      src.buffer=track;
      src.connect(dest);
      await ctx.resume();
      src.start(ctx.currentTime+0.65);
      return Date.now()+650;
    },pcm.toString('base64'));
    stage = 'transcript and suggestions';
    await a.waitForFunction(()=>window.probe.events.some(e=>e.type==='suggestions'),null,{timeout:18000});
    await delay(250);
    verify('UI transcript, warnings, suggestions',await a.evaluate(()=>['Live transcript','Warning','Suggested replies'].every(t=>document.body.innerText.toLowerCase().includes(t.toLowerCase()))));
    const log = await events();
    const tr = log.filter(e=>e.final).at(-1);
    const replies = log.filter(e=>e.type==='suggestions').at(-1);
    mark('fixture result', [tr?.text,replies?.provider,replies?.latency,replies?.options,log.flatMap(e=>e.conflicts||[])]);
    mark('ms after fixture end to final / final to suggestions', [tr.time-t-pcm.length/32,replies.time-tr.time]);
    const audio = async (label,tap) => {
      stage=label;
      const before = Date.now();
      await tap();
      await r.waitForFunction(s=>window.probe.samples.some(([t])=>t>s),before,{timeout:12000});
      const first=await r.evaluate(s=>window.probe.samples.find(([t])=>t>s)[0],before);
      await r.waitForFunction(s=>window.probe.events.some(e=>e.status==='idle'&&e.time>s),before);
      await delay(500);
      mark(label+' click-start to first audio ms / peak RMS',[first-before,await r.evaluate(s=>Math.max(...window.probe.samples.filter(([t])=>t>s).map(x=>x[1])),before)]);
      return first;
    };
    verify('silent before approval',await r.evaluate(()=>window.probe.samples.length===0));
    assert.equal(replies.options.length, 3);
    for (const kind of ['budget_conflict','time_conflict']) assert.ok(log.some(e=>e.conflicts?.includes(kind)));
    const choice = replies.options.find(x=>!x.includes('800') && /\?|please|moment/i.test(x));
    if(!choice) throw Error('no safe choice');
    const first=await audio('suggestion',()=>a.getByText(choice,{exact:true}).last().click({timeout:4500}));
    mark('fixture start to first reply ms',first-t);
    await a.getByPlaceholder('Type a custom reply…').fill('Thank you for checking.');
    await audio('custom',()=>a.getByLabel('Speak custom reply').click());
    await audio('quick',()=>click(a,'Please repeat that.'));
    const mic = await Promise.all([a,r].map(p=>p.evaluate(()=>window.probe.mic)));
    mark('mic requests',mic);
    assert.deepEqual(mic,[0,1]);
    verify('regular audio playing',await r.evaluate(()=>Array.from(document.querySelectorAll('audio')).some(el=>!el.paused&&!el.muted&&el.currentTime>0)));
    stage='summary';
    await a.getByLabel('End call').click();
    await a.waitForFunction(()=>document.body.innerText.toLowerCase().includes('confirmed details'));
    mark('in-session summary visible');
    await r.waitForFunction(()=>document.body.innerText.includes('Ended'));
    verify('regular receives only public status events', await r.evaluate(()=>
      window.probe.events.some(e=>e.status==='speaking') && window.probe.events.every(e=>e.type==='speaking_status')));
    const response = await fetch(api+'/calls/'+callId,{headers:{Authorization:'Bearer '+accounts.assisted.accessToken}});
    assert.equal((await response.json()).status, 'completed');
    finished=true;
  } catch(err) {
    mark('failed stage', [stage,err.name]);
    for(const p of pages) {
      mark('page state',await p.evaluate(()=>[location.pathname,window.probe?.mic,
        !!window.dest,!!window.remoteTrack,window.probe?.events.map(e=>e.type)]).catch(()=>null));
    }
    process.exitCode=1;
  } finally {
    if (callId && !finished) await fetch(api+'/calls/'+callId+'/end',{method:'POST',headers:{Authorization:'Bearer '+accounts.assisted.accessToken}}).catch(()=>{});
    await browser.close();
  }
}
main().catch(err=>{mark('runner failure',err.name);process.exitCode=1});
