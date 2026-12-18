import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:rollcall/evidence.dart';

void main() {
  test('sealed evidence is bound to the account and detects modification', () {
    final vault = Vault(randomBytes(32));
    final installation = Installation(randomBytes(32));
    final value = installation.sign({
      'id': 'class',
      'token': 'signed challenge',
    });
    expect(base64Decode(value['signature']).length, 64);
    expect(base64Decode(installation.public).length, 65);
    final blob = vault.seal(value, 'student');
    expect(vault.open(blob, 'student'), value);
    expect(() => vault.open(blob, 'other'), throwsA(anything));
    blob[20] ^= 1;
    expect(() => vault.open(blob, 'student'), throwsA(anything));
  });
}
