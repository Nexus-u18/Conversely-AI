// Ambient declarations for CSS and CSS module imports used on web.
declare module '*.module.css' {
  const classes: Record<string, string>;
  export default classes;
}

declare module '*.css';
