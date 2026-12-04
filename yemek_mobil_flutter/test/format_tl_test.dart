import 'package:flutter_test/flutter_test.dart';

import 'package:yemek_mobil_flutter/main.dart';

void main() {
  test('formatTl Turkce fiyat bicimi', () {
    expect(formatTl(20), '20 TL');
    expect(formatTl(36.5), '36,50 TL');
    expect(formatTl(12.999), '13 TL');
    expect(formatTl(0.5), '0,50 TL');
  });
}
