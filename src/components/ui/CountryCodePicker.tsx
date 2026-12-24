import { ChevronDown, Search, X } from 'lucide-react-native';
import React, { useMemo, useState } from 'react';
import {
  FlatList,
  Modal,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Colors, Radius, Spacing } from '@/constants/colors';

export interface CountryCodeOption {
  code: string;
  country: string;
  iso: string;
}

export const COUNTRY_CODES: CountryCodeOption[] = [
  { iso: 'IN', country: 'India', code: '+91' },
  { iso: 'US', country: 'United States', code: '+1' },
  { iso: 'GB', country: 'United Kingdom', code: '+44' },
  { iso: 'CA', country: 'Canada', code: '+1' },
  { iso: 'AU', country: 'Australia', code: '+61' },
  { iso: 'DE', country: 'Germany', code: '+49' },
  { iso: 'FR', country: 'France', code: '+33' },
  { iso: 'SG', country: 'Singapore', code: '+65' },
  { iso: 'AE', country: 'United Arab Emirates', code: '+971' },
  { iso: 'JP', country: 'Japan', code: '+81' },
  { iso: 'BR', country: 'Brazil', code: '+55' },
  { iso: 'ZA', country: 'South Africa', code: '+27' },
];

interface CountryCodePickerProps {
  value: CountryCodeOption;
  onChange: (option: CountryCodeOption) => void;
}

export function CountryCodePicker({ value, onChange }: CountryCodePickerProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return COUNTRY_CODES;
    return COUNTRY_CODES.filter(
      (item) =>
        item.country.toLowerCase().includes(q) ||
        item.iso.toLowerCase().includes(q) ||
        item.code.includes(q),
    );
  }, [query]);

  return (
    <>
      <Pressable
        onPress={() => setOpen(true)}
        accessibilityRole="button"
        accessibilityLabel="Select country code"
        style={({ pressed }) => [styles.trigger, pressed && styles.pressed]}>
        <Text style={styles.triggerIso}>{value.iso}</Text>
        <Text style={styles.triggerCode}>{value.code}</Text>
        <ChevronDown size={15} color={Colors.charcoalLight} />
      </Pressable>

      <Modal
        visible={open}
        animationType="slide"
        presentationStyle="pageSheet"
        onRequestClose={() => setOpen(false)}>
        <SafeAreaView style={styles.modalSafe}>
          <View style={styles.modalHeader}>
            <Text style={styles.modalTitle}>Select country code</Text>
            <Pressable
              onPress={() => setOpen(false)}
              style={styles.closeBtn}
              accessibilityRole="button"
              accessibilityLabel="Close">
              <X size={20} color={Colors.charcoal} />
            </Pressable>
          </View>

          <View style={styles.searchBox}>
            <Search size={16} color={Colors.charcoalLight} />
            <TextInput
              value={query}
              onChangeText={setQuery}
              placeholder="Search country or code"
              placeholderTextColor={Colors.charcoalLight}
              style={styles.searchInput}
              autoCorrect={false}
            />
          </View>

          <FlatList
            data={filtered}
            keyExtractor={(item) => `${item.iso}-${item.code}`}
            keyboardShouldPersistTaps="handled"
            renderItem={({ item }) => {
              const selected =
                item.iso === value.iso && item.code === value.code;
              return (
                <Pressable
                  onPress={() => {
                    onChange(item);
                    setOpen(false);
                    setQuery('');
                  }}
                  style={[styles.row, selected && styles.rowSelected]}>
                  <Text style={styles.rowIso}>{item.iso}</Text>
                  <Text style={styles.rowCountry}>{item.country}</Text>
                  <Text style={styles.rowCode}>{item.code}</Text>
                </Pressable>
              );
            }}
          />
        </SafeAreaView>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  trigger: {
    height: 54,
    marginTop: 12,
    paddingHorizontal: Spacing.md,
    borderRadius: 20,
    borderWidth: 1.1,
    borderColor: Colors.sageGrey,
    backgroundColor: 'transparent',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
  },
  triggerIso: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.charcoalLight,
  },
  triggerCode: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  pressed: {
    opacity: 0.75,
  },
  modalSafe: {
    flex: 1,
    backgroundColor: Colors.offWhite,
  },
  modalHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: Spacing.xl,
    paddingVertical: Spacing.lg,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  closeBtn: {
    width: 36,
    height: 36,
    borderRadius: Radius.full,
    backgroundColor: Colors.stone,
    alignItems: 'center',
    justifyContent: 'center',
  },
  searchBox: {
    flexDirection: 'row',
    alignItems: 'center',
    marginHorizontal: Spacing.xl,
    marginBottom: Spacing.md,
    paddingHorizontal: Spacing.lg,
    height: 46,
    borderRadius: Radius.full,
    borderWidth: 1,
    borderColor: Colors.sageGrey,
    backgroundColor: Colors.white,
    gap: Spacing.sm,
  },
  searchInput: {
    flex: 1,
    fontSize: 15,
    color: Colors.charcoal,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: Spacing.xl,
    paddingVertical: Spacing.lg,
    borderBottomWidth: 1,
    borderBottomColor: Colors.stone,
    gap: Spacing.md,
  },
  rowSelected: {
    backgroundColor: Colors.oliveSoft,
  },
  rowIso: {
    width: 28,
    fontSize: 13,
    fontWeight: '600',
    color: Colors.olive,
  },
  rowCountry: {
    flex: 1,
    fontSize: 15,
    color: Colors.charcoal,
  },
  rowCode: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.charcoalLight,
  },
});
