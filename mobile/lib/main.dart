import 'dart:async';
import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:qr_flutter/qr_flutter.dart';

import 'service.dart';

void main() => runApp(
  MaterialApp(
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      colorSchemeSeed: const Color(0xff6844e9),
      useMaterial3: true,
    ),
    home: const Rollcall(),
  ),
);

class Rollcall extends StatefulWidget {
  const Rollcall({super.key});
  @override
  State<Rollcall> createState() => _RollcallState();
}

class _RollcallState extends State<Rollcall> {
  final service = Service();
  final code = TextEditingController(),
      identifier = TextEditingController(),
      password = TextEditingController();
  Json? home, live;
  String note = '', mid = '';
  bool busy = true, ready = false, polling = false;
  Timer? timer;
  Json? get user => home?['user'];
  bool get student => user?['role'] == 'student';
  @override
  void initState() {
    super.initState();
    run(() async {
      await service.init();
      ready = true;
      final cached = await service.storage.read(key: 'profile-${Service.base}');
      if (cached != null) {
        final u = jsonDecode(cached);
        if (u['role'] == 'student' &&
            u['expires'] > DateTime.now().millisecondsSinceEpoch) {
          home = {'user': u, 'courses': [], 'sessions': []};
        }
        try {
          await load();
        } on Failure catch (e) {
          if (e.status == 401) {
            home = null;
          }
          rethrow;
        }
      }
    });
    timer = Timer.periodic(const Duration(seconds: 2), poll);
  }

  @override
  void dispose() {
    timer?.cancel();
    for (final field in [code, identifier, password]) {
      field.dispose();
    }
    service.client.close(force: true);
    super.dispose();
  }

  Future<void> run(Future<void> Function() action) async {
    setState(() {
      busy = true;
      note = '';
    });
    try {
      await action();
    } on Failure catch (e) {
      note = e.message;
    } catch (_) {
      note = 'Unable to finish. Check connectivity, storage and permissions.';
    }
    if (mounted) setState(() => busy = false);
  }

  Future<void> load() async {
    final Json d = await service.api('home?view=Dashboard');
    final u = d['user'];
    if (!['student', 'faculty'].contains(u['role'])) {
      throw Failure(403, 'Use the web portal for this role.');
    }
    if (u['role'] == 'student') {
      final reg = await service.api(
        'register',
        service.device.sign({'register': u['id']}),
      );
      if (reg['trusted'] != true) {
        note = 'New installation. Ask your administrator for review.';
      }
    }
    await service.storage.write(
      key: 'profile-${Service.base}',
      value: jsonEncode({
        ...u,
        'expires': DateTime.now()
            .add(const Duration(hours: 8))
            .millisecondsSinceEpoch,
      }),
    );
    home = d;
    if (student) await sync();
  }

  Future<void> sync({bool liveScan = false}) async {
    final result = await service.sync(user!['id'], live: liveScan);
    if (result.isNotEmpty) note = result;
  }

  Future<void> poll(Timer t) async {
    if (busy || polling || home == null) return;
    if (mid.isEmpty && (!student || t.tick % 5 != 0)) return;
    polling = true;
    final current = mid;
    try {
      if (current.isNotEmpty) {
        final m = await service.api('session/$current?limit=0');
        if (mid == current) live = m;
      } else if (student && t.tick % 5 == 0) {
        await sync();
      }
    } catch (_) {
      live = null;
      note = 'Connection unavailable. Retrying…';
    } finally {
      polling = false;
      if (mounted) setState(() {});
    }
  }

  Future<void> scan() async {
    bool captured = false;
    final token = await Navigator.push<String>(
      context,
      MaterialPageRoute(
        builder: (context) => Scaffold(
          appBar: AppBar(title: const Text('Scan class code')),
          body: MobileScanner(
            onDetect: (capture) {
              for (final b in capture.barcodes) {
                if (!captured && b.rawValue?.startsWith('v1.') == true) {
                  captured = true;
                  Navigator.pop(context, b.rawValue);
                  break;
                }
              }
            },
          ),
        ),
      ),
    );
    if (token == null) return;
    await service.capture(user!['id'], token, await location());
    note = 'Pending synchronization';
    await sync(liveScan: true);
  }

  Widget login() => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Text('Sign in', style: Theme.of(context).textTheme.headlineMedium),
      for (final entry in {
        'Institution code': code,
        'Student or faculty ID': identifier,
        'Password': password,
      }.entries)
        TextField(
          controller: entry.value,
          decoration: InputDecoration(labelText: entry.key),
          obscureText: entry.value == password,
        ),
      const SizedBox(height: 24),
      FilledButton(
        onPressed: ready && !busy
            ? () => run(() async {
                await service.api('login', {
                  'code': code.text,
                  'identifier': identifier.text,
                  'password': password.text,
                });
                password.clear();
                await load();
              })
            : null,
        child: const Text('Sign in'),
      ),
    ],
  );
  Widget session() {
    final m = live;
    return Column(
      children: [
        TextButton(
          onPressed: () => setState(() {
            mid = '';
            live = null;
          }),
          child: const Text('Back to classes'),
        ),
        if (m == null)
          const LinearProgressIndicator()
        else ...[
          Text(m['subject'], style: Theme.of(context).textTheme.headlineSmall),
          if (m['qr'] != null)
            QrImageView(
              data: m['qr']['token'],
              backgroundColor: Colors.white,
              size: 310,
            ),
          Text(
            '${m['state']} · ${(m['counts'] as Map).entries.where((e) => e.key != 'Unmarked').fold<int>(0, (n, e) => n + (e.value as int))} of ${(m['counts'] as Map).values.fold<int>(0, (n, e) => n + (e as int))} marked',
          ),
          if (!m['located'])
            const Text('Location unavailable. Scans require review.'),
          if (m['state'] == 'Open')
            OutlinedButton(
              onPressed: busy
                  ? null
                  : () => run(() async {
                      await service.api('session/$mid', {'action': 'Close'});
                      live = null;
                      mid = '';
                      home = await service.api('home?view=Dashboard');
                    }),
              child: const Text('Close attendance'),
            ),
        ],
      ],
    );
  }

  String? currentClass(String course) {
    for (final row in home!['sessions']) {
      if (row['course'] == course &&
          ['Open', 'Paused'].contains(row['state']) &&
          DateTime.parse(row['ends']).isAfter(DateTime.now())) {
        return row['id'] as String;
      }
    }
    return null;
  }

  Widget dashboard() => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Text(user!['name'], style: Theme.of(context).textTheme.headlineMedium),
      Text(user!['university']),
      const SizedBox(height: 20),
      const Text(
        'Location is requested once per start or scan to compare proximity. Uncertain scans go to your administrator.',
      ),
      if (student)
        FilledButton.icon(
          onPressed: busy ? null : () => run(scan),
          icon: const Icon(Icons.qr_code_scanner),
          label: const Text('Scan attendance'),
        ),
      const SizedBox(height: 20),
      Text('Today', style: Theme.of(context).textTheme.titleLarge),
      for (final c in home!['courses'])
        Card(
          child: ListTile(
            title: Text(c['subject']),
            subtitle: Text("${c['slot']} · ${c['room']}"),
            trailing: student
                ? null
                : TextButton(
                    onPressed: busy
                        ? null
                        : () => run(() async {
                            mid = currentClass(c['id']) ?? await service.api('start', {
                              'course': c['id'],
                              'fix': await location(),
                            });
                            live = await service.api('session/$mid?limit=0');
                          }),
                    child: Text(currentClass(c['id']) == null ? 'Start' : 'View'),
                  ),
          ),
        ),
      const SizedBox(height: 20),
      ExpansionTile(title: const Text('Attendance history'), children: [
      for (final s in home!['sessions'].take(25))
        ListTile(
          title: Text(s['subject']),
          subtitle: Text(s['started'].substring(0, 10)),
          trailing: Text(s['status'] ?? s['state']),
          onTap: student ? null : () => setState(() => mid = s['id']),
        ),
      ]),
    ],
  );
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('Rollcall'),
      actions: [
        if (home != null) ...[
          IconButton(
            onPressed: busy ? null : () => run(load),
            icon: const Icon(Icons.refresh),
          ),
          IconButton(
            onPressed: busy
                ? null
                : () => run(() async {
                    await service.api('logout', {});
                    await service.storage.delete(key: Service.base);
                    await service.storage.delete(
                      key: 'profile-${Service.base}',
                    );
                    home = null;
                    mid = '';
                    live = null;
                  }),
            icon: const Icon(Icons.logout),
          ),
        ],
      ],
    ),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(22),
        children: [
          if (busy) const LinearProgressIndicator(),
          if (note.isNotEmpty)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Text(note),
              ),
            ),
          if (home == null)
            login()
          else if (mid.isNotEmpty)
            session()
          else
            dashboard(),
        ],
      ),
    ),
  );
}
