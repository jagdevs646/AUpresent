import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';

import 'package:pointycastle/export.dart';

Uint8List randomBytes(int n) {
  final rng = Random.secure();
  return Uint8List.fromList(List.generate(n, (_) => rng.nextInt(256)));
}

Uint8List fixed(BigInt number) {
  final hex = number.toRadixString(16).padLeft(64, '0');
  return Uint8List.fromList(
    List.generate(
      32,
      (i) => int.parse(hex.substring(i * 2, i * 2 + 2), radix: 16),
    ),
  );
}

class Installation {
  final domain = ECDomainParameters('prime256v1');
  late final ECPrivateKey _private;
  late final String public;
  Installation(Uint8List seed) {
    final n = BigInt.parse(
      seed.map((v) => v.toRadixString(16).padLeft(2, '0')).join(),
      radix: 16,
    );
    final scalar = n % (domain.n - BigInt.one) + BigInt.one;
    _private = ECPrivateKey(scalar, domain);
    public = base64Encode((domain.G * scalar)!.getEncoded(false));
  }
  Map<String, dynamic> sign(Map<String, dynamic> evidence) {
    final data = jsonEncode(evidence);
    final signer = ECDSASigner(SHA256Digest(), HMac(SHA256Digest(), 64))
      ..init(true, PrivateKeyParameter<ECPrivateKey>(_private));
    final signature = signer.generateSignature(
      Uint8List.fromList(utf8.encode(data)),
    ) as ECSignature;
    return {
      'key': public,
      'data': data,
      'signature': base64Encode([...fixed(signature.r), ...fixed(signature.s)]),
    };
  }
}

class Vault {
  final Uint8List key;
  Vault(this.key);
  Uint8List _process(bool encrypt, Uint8List data, Uint8List iv, String owner) {
    final cipher = GCMBlockCipher(AESEngine())
      ..init(
        encrypt,
        AEADParameters(
          KeyParameter(key),
          128,
          iv,
          Uint8List.fromList(utf8.encode(owner)),
        ),
      );
    return cipher.process(data);
  }

  Uint8List seal(Map value, String owner) {
    final iv = randomBytes(12);
    return Uint8List.fromList([
      ...iv,
      ..._process(
        true,
        Uint8List.fromList(utf8.encode(jsonEncode(value))),
        iv,
        owner,
      ),
    ]);
  }

  Map<String, dynamic> open(Uint8List value, String owner) => jsonDecode(
    utf8.decode(
      _process(false, value.sublist(12), value.sublist(0, 12), owner),
    ),
  );
}
