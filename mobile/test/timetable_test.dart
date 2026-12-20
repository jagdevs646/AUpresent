import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rollcall/timetable.dart';

void main() {
  testWidgets('One tap starts the scheduled class with an optional tally', (
    tester,
  ) async {
    final counts = <int?>[];
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: TeachingNow(
            period: {
              'subject': 'Physics',
              'slot': '10:00',
              'until': '11:00',
              'code': 'P1',
              'section': 'A',
              'kind': 'Lab',
              'room': '302',
            },
            busy: false,
            onStart: (row, n) {
              expect(row['subject'], 'Physics');
              counts.add(n);
            },
          ),
        ),
      ),
    );
    final start = find.text('Start attendance');
    await tester.tap(start);
    expect(counts, [null]);
    for (final value in ['0', '12']) {
      await tester.enterText(find.byType(TextField), value);
      await tester.pumpAndSettle();
      await tester.tap(start);
    }
    expect(counts, [null, 12]);
  });
}
