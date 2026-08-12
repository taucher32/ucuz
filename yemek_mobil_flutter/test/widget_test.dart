import 'package:flutter_test/flutter_test.dart';

import 'package:yemek_mobil_flutter/main.dart';

void main() {
  testWidgets('Search page renders', (WidgetTester tester) async {
    await tester.pumpWidget(const YemekApp());

    expect(find.text('Ucuz yemek ara'), findsOneWidget);
    expect(find.text('Baglaniyor...'), findsOneWidget);
  });
}
