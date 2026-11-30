import 'package:flutter_test/flutter_test.dart';
import 'package:workzone_supervisor/utils/time_utils.dart';

void main() {
  group('normalizeTime - values that used to crash Postgres', () {
    test('bare hour (the reported 22007 value "10")', () {
      expect(normalizeTime('10'), '10:00:00');
      expect(normalizeTime('9'), '09:00:00');
      expect(normalizeTime('0'), '00:00:00');
      expect(normalizeTime('23'), '23:00:00');
      expect(normalizeTime('  10  '), '10:00:00');
    });

    test('compact hour+minute', () {
      expect(normalizeTime('930'), '09:30:00');
      expect(normalizeTime('1030'), '10:30:00');
    });
  });

  group('normalizeTime - valid clock forms', () {
    test('hour and minute', () {
      expect(normalizeTime('10:30'), '10:30:00');
      expect(normalizeTime('09:05'), '09:05:00');
      expect(normalizeTime('10.30'), '10:30:00');
      expect(normalizeTime('10,30'), '10:30:00');
    });

    test('with seconds', () {
      expect(normalizeTime('10:30:45'), '10:30:45');
      expect(normalizeTime('23:59:59'), '23:59:59');
    });

    test('12-hour clock', () {
      expect(normalizeTime('9:30 AM'), '09:30:00');
      expect(normalizeTime('9:30 am'), '09:30:00');
      expect(normalizeTime('9:30AM'), '09:30:00');
      expect(normalizeTime('9:30 PM'), '21:30:00');
      expect(normalizeTime('10 pm'), '22:00:00');
      expect(normalizeTime('12 PM'), '12:00:00');
      expect(normalizeTime('12 am'), '00:00:00');
      expect(normalizeTime('1 PM'), '13:00:00');
    });
  });

  group('normalizeTime - blank input', () {
    test('maps to null (so the column stays empty, not invalid)', () {
      expect(normalizeTime(null), isNull);
      expect(normalizeTime(''), isNull);
      expect(normalizeTime('   '), isNull);
    });
  });

  group('normalizeTime - rejected input', () {
    test('out-of-range components', () {
      expect(normalizeTime('24'), isNull);
      expect(normalizeTime('25'), isNull);
      expect(normalizeTime('10:75'), isNull);
      expect(normalizeTime('10:30:99'), isNull);
      expect(normalizeTime('13 PM'), isNull);
      expect(normalizeTime('0 AM'), isNull);
    });

    test('non-numeric or malformed text', () {
      expect(normalizeTime('abc'), isNull);
      expect(normalizeTime('10:30:45:00'), isNull);
      expect(normalizeTime('10:30:450'), isNull);
      expect(normalizeTime('tomorrow'), isNull);
      expect(normalizeTime(':'), isNull);
      expect(normalizeTime('AM'), isNull);
    });
  });
}
