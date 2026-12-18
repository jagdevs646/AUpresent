import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:sqflite/sqflite.dart';
import 'package:geolocator/geolocator.dart';
import 'package:uuid/uuid.dart';

import 'evidence.dart';

typedef Json = Map<String, dynamic>;

class Failure implements Exception {
  final int status;
  final String message;
  Failure(this.status, this.message);
  @override
  String toString() => message;
}

class Service {
  static const base = String.fromEnvironment('API_ORIGIN');
  final storage = const FlutterSecureStorage();
  final client = HttpClient()..connectionTimeout = const Duration(seconds: 6);
  late final Installation device;
  late final Vault vault;
  late final Database db;
  bool sending = false;
  final Set<String> processing = {};
  Future<Uint8List> secret(String name) async {
    final stored = await storage.read(key: name);
    if (stored != null) return base64Decode(stored);
    final key = randomBytes(32);
    await storage.write(key: name, value: base64Encode(key));
    return key;
  }

  Future<void> init() async {
    device = Installation(await secret('device'));
    vault = Vault(await secret('vault'));
    db = await openDatabase(
      '${await getDatabasesPath()}/rollcall.db',
      version: 1,
      onCreate: (db, _) => db.execute(
        'CREATE TABLE queue(id TEXT PRIMARY KEY, owner TEXT, payload BLOB NOT NULL)',
      ),
    );
  }

  Future<dynamic> api(String path, [Json? body]) async {
    if (!base.startsWith('https://')) {
      throw Failure(0, 'Configure a secure API origin.');
    }
    final req = await client.openUrl(
      body == null ? 'GET' : 'POST',
      Uri.parse('$base/api/$path'),
    );
    req.followRedirects = false;
    final token = await storage.read(key: base);
    if (token != null) req.cookies.add(Cookie('session', token));
    req.headers.set('X-Rollcall', '1');
    if (body != null) {
      req.headers.contentType = ContentType.json;
      req.add(utf8.encode(jsonEncode(body)));
    }
    final res = await req.close().timeout(
      Duration(seconds: path == "submit" || path == "receipt" ? 35 : 10),
    );
    final result = jsonDecode(await res.transform(utf8.decoder).join());
    if (res.statusCode >= 300) {
      throw Failure(res.statusCode, result['detail'] ?? 'Request refused');
    }
    if (path == 'login') {
      await storage.write(
        key: base,
        value: res.cookies.firstWhere((c) => c.name == 'session').value,
      );
    }
    return result;
  }

  Future<void> capture(String owner, String token, Json? fix) async {
    final id = const Uuid().v4();
    latest = id;
    final data = device.sign({
      'id': id,
      'student': owner,
      'token': token,
      'fix': fix,
      'scanned': DateTime.now().millisecondsSinceEpoch / 1000,
    });
    await db.insert('queue', {
      'id': id,
      'owner': owner,
      'payload': vault.seal(data, owner),
    });
  }

  Future<String> sync(String owner, {bool live = false}) async {
    if (sending) return 'Pending synchronization';
    sending = true;
    final messages = <String>[];
    try {
      for (final row in await db.query(
        'queue',
        where: 'owner=?',
        whereArgs: [owner],
      )) {
        final body = vault.open(row['payload'] as Uint8List, owner);
        try {
          final id = row['id'] as String;
          final result = processing.contains(id)
              ? await api('receipt', {'id': id})
              : await api('submit', {
                  ...body,
                  'offline': !live || row['id'] != latest,
                });
          messages.add(result['status']);
          if (result['status'] == 'Processing') {
            processing.add(id);
            continue;
          }
          processing.remove(id);
        } on Failure catch (e) {
          if (![400, 403, 409, 422].contains(e.status)) rethrow;
          messages.add(e.message);
        }
        await db.delete('queue', where: 'id=?', whereArgs: [row['id']]);
      }
    } catch (_) {
      messages.add('Pending synchronization');
    } finally {
      sending = false;
    }
    return messages.join(' · ');
  }

  String? latest;
}

Future<Json?> location() async {
  try {
    final perm = await Geolocator.requestPermission();
    if (![
      LocationPermission.always,
      LocationPermission.whileInUse,
    ].contains(perm)) {
      return null;
    }
    final p = await Geolocator.getCurrentPosition().timeout(
      const Duration(seconds: 4),
    );
    return {
      'lat': p.latitude,
      'lon': p.longitude,
      'accuracy': p.accuracy,
      'at': p.timestamp.millisecondsSinceEpoch / 1000,
    };
  } catch (_) {
    return null;
  }
}
