import 'package:flutter_test/flutter_test.dart';

import 'package:jarvis_mobile/main.dart';

void main() {
  testWidgets('FRIDAY shell renders', (WidgetTester tester) async {
    await tester.pumpWidget(const FridayApp());
    expect(find.textContaining('F.R.I.D.A.Y'), findsOneWidget);
  });
}
