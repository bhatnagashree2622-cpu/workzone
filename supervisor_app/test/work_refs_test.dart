import 'package:flutter_test/flutter_test.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:workzone_supervisor/utils/work_refs.dart';

void main() {
  group('looksLikeUuid', () {
    test('accepts uuids', () {
      expect(looksLikeUuid('f53d3443-25ed-4025-a80e-166c1f887384'), isTrue);
      expect(looksLikeUuid('  11111111-1111-1111-1111-111111111111 '), isTrue);
      expect(looksLikeUuid('C8EA833E-0F09-4386-A08A-EC87AAC539B3'), isTrue);
    });

    test('rejects the human work code (the reported 22P02 value)', () {
      expect(looksLikeUuid('WK6JTMM06D'), isFalse);
      expect(looksLikeUuid('WK-SYNC-974448'), isFalse);
      expect(looksLikeUuid(''), isFalse);
      expect(looksLikeUuid('   '), isFalse);
      expect(looksLikeUuid('not-a-uuid'), isFalse);
    });
  });

  group('resolveWorkUuid', () {
    final client = SupabaseClient('https://example.supabase.co', 'anon-key');

    test('uuid fast path returns the value without any network call', () async {
      const uuid = 'c8ea833e-0f09-4386-a08a-ec87aac539b3';
      expect(await resolveWorkUuid(client, uuid), uuid);
      expect(await resolveWorkUuid(client, '  $uuid  '), uuid);
    });

    test('blank input resolves to null without any network call', () async {
      expect(await resolveWorkUuid(client, null), isNull);
      expect(await resolveWorkUuid(client, ''), isNull);
      expect(await resolveWorkUuid(client, '    '), isNull);
    });

    // A `WK…` code needs a real lookup against work_assignments, so that path
    // is covered end-to-end by the live-database check instead of this test.
  });
}
