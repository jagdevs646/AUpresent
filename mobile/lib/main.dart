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
      colorSchemeSeed: const Color(0xff18243c),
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
  Timer? timer, rotation;
  String portal = 'student';
  final freshness = Stopwatch();
  int lifetime = 0;
  bool get facultyTheme => (user?['role'] ?? portal) == 'faculty';

  void displaySession(Json m) {
    rotation?.cancel();
    live = m;
    freshness..reset()..start();
    final qr = m['qr'];
    lifetime = qr == null ? 0 : ((qr['expires'] as num)*1000).round() -
        DateTime.parse(m['server']).millisecondsSinceEpoch;
    if (lifetime > 0) {
      final sessionId = mid;
      rotation = Timer(Duration(milliseconds: lifetime + 10), () {
        if (!mounted || mid != sessionId) return;
        setState(() {});
        if (timer != null) unawaited(poll(timer!));
      });
    }
  }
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
    rotation?.cancel();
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
        if (mounted && mid == current) {
          displaySession(m);
          if (note == 'Connection unavailable. Retrying…') note = '';
        }
      } else if (student && t.tick % 5 == 0) {
        await sync();
      }
    } catch (_) {
      if (mid == current && live != null) {
        lifetime = 0;
      } else if (mid == current) {
        note = 'Connection unavailable. Retrying…';
      }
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
      SegmentedButton<String>(
        segments: const [
          ButtonSegment(value: 'student', label: Text('Student')),
          ButtonSegment(value: 'faculty', label: Text('Faculty')),
        ],
        selected: {portal},
        showSelectedIcon: false,
        onSelectionChanged: busy ? null : (selected) => setState(() {
          portal = selected.first;
          identifier.clear();
          password.clear();
          note = '';
        }),
      ),
      const SizedBox(height: 24),
      Text(facultyTheme ? 'Faculty sign in' : 'Student sign in',
          style: Theme.of(context).textTheme.headlineMedium),
      for (final entry in {
        'Institution code': code,
        (facultyTheme ? 'Faculty ID' : 'Student ID'): identifier,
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
                  'portal': portal,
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
  Future<void> openClass(Json course) async {
    final current = currentClass(course['id']);
    if (current == null) {
      String value = '';
      final choice = await showDialog<String>(
        context: context,
        builder: (dialog) => StatefulBuilder(builder: (context, redraw) {
          final n = int.tryParse(value);
          final valid = value.isEmpty || (n != null && n > 0 && n <= 2147483647);
          return AlertDialog(
            title: Text(course['subject']),
            content: SingleChildScrollView(child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  keyboardType: TextInputType.number,
                  decoration: InputDecoration(
                    labelText: 'Headcount (optional)',
                    errorText: valid ? null : 'Enter a positive whole number',
                  ),
                  onChanged: (v) => redraw(() => value = v.trim()),
                ),
                const SizedBox(height: 12),
                const Text('Leave blank to use the full roster. Attendance closes when the target or full roster is confirmed.'),
              ],
            )),
            actions: [
              TextButton(onPressed: () => Navigator.pop(dialog), child: const Text('Cancel')),
              FilledButton(
                onPressed: valid ? () => Navigator.pop(dialog, value) : null,
                child: const Text('Start session'),
              ),
            ],
          );
        }),
      );
      if (choice == null || !mounted) return;
      mid = await service.api('start', {
        'course': course['id'],
        'headcount': int.tryParse(choice),
        'fix': await location(),
      });
    } else {
      mid = current;
    }
    final Json response = await service.api('session/$mid?limit=0');
    if (mounted) displaySession(response);
  }

  Widget session() {
    final m = live;
    final remaining = lifetime - freshness.elapsedMilliseconds;
    final interval = (m?['policy']?['seconds'] as int? ?? 5) * 1000;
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
          ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 310),
            child: AspectRatio(
              aspectRatio: 1,
              child: m['qr'] != null && lifetime > freshness.elapsedMilliseconds
                ? QrImageView(data: m['qr']['token'], backgroundColor: Colors.white)
                : Center(child: Text(m['state'] == 'Open'
                    ? (DateTime.parse(m['ends']).isAfter(DateTime.parse(m['server']))
                        ? 'Refreshing…' : 'Window expired')
                    : m['state'])),
            ),
          ),
          SizedBox(
            width: 280,
            height: 32,
            child: TweenAnimationBuilder<double>(
              key: ValueKey(m['qr']?['token']),
              tween: Tween<double>(
                begin: (remaining / interval).clamp(0.0, 1.0).toDouble(),
                end: 0,
              ),
              duration: Duration(milliseconds: remaining > 0 ? remaining : 0),
              builder: (context, fraction, child) => Column(children: [
                LinearProgressIndicator(value: remaining > 0 ? fraction : 0, minHeight: 3),
                const SizedBox(height: 4),
                Text(remaining > 0 ? 'Refresh in ${(fraction * interval / 1000).ceil()}s' : '',
                  style: Theme.of(context).textTheme.bodySmall),
              ]),
            ),
          ),
          const SizedBox(height: 12),
          Text('${m["accepted_count"]} of ${targetFor(m)} confirmed'),
          if (m['auto_closed'] == true)
            const Text('Attendance saved · Closed automatically'),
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

  int targetFor(Json m) {
    final size = m['roster_size'] as int? ?? 0;
    final expected = m['expected_count'] as int?;
    return expected != null && expected < size ? expected : size;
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
                        : () => run(() => openClass(c)),
                    child: Text(currentClass(c['id']) == null ? 'Start' : 'View'),
                  ),
          ),
        ),
      const SizedBox(height: 20),
      if (student)
        OutlinedButton.icon(
          icon: const Icon(Icons.history),
          label: const Text('Attendance history'),
          onPressed: busy ? null : () => Navigator.push<void>(context, MaterialPageRoute(
            builder: (_) => SemesterPage(service: service, home: home!),
          )),
        )
      else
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
  Widget build(BuildContext context) => Theme(
    data: ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(
        seedColor: facultyTheme ? const Color(0xff7b1d19) : const Color(0xff18243c),
        primary: facultyTheme ? const Color(0xff7b1d19) : const Color(0xff18243c),
        onPrimary: Colors.white,
      ),
      scaffoldBackgroundColor: Colors.white,
    ),
    child: Scaffold(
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
    ),
  );
}

class SemesterPage extends StatefulWidget {
  final Service service;
  final Json home;
  const SemesterPage({super.key, required this.service, required this.home});

  @override
  State<SemesterPage> createState() => _SemesterPageState();
}

class _SemesterPageState extends State<SemesterPage> {
  String selected = '';
  late Future<List<dynamic>> records;
  List get terms => widget.home['semesters'] ?? [];

  @override
  void initState() {
    super.initState();
    for (final t in terms) {
      if (t['current_term'] == true) {
        selected = t['id'];
        break;
      }
    }
    records = read();
  }

  Future<List<dynamic>> read() async {
    if (selected.isEmpty) return widget.home['sessions'];
    return await widget.service.api('semesters/$selected');
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Attendance history')),
    body: SafeArea(child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 20),
      child: Column(children: [
        DropdownButton<String>(
          value: selected,
          isExpanded: true,
          items: [
            const DropdownMenuItem(value: '', child: Text('Recent classes')),
            for (final t in terms)
              DropdownMenuItem(value: t['id'] as String, child: Text(t['name'])),
          ],
          onChanged: (id) => setState(() {
            selected = id ?? '';
            records = read();
          }),
        ),
        if (terms.isEmpty) const Text('Your administrator has not added semester dates yet.'),
        Expanded(child: FutureBuilder<List<dynamic>>(
          future: records,
          builder: (context, snapshot) {
            if (snapshot.connectionState != ConnectionState.done) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snapshot.hasError) {
              return Center(child: TextButton(
                onPressed: () => setState(() => records = read()),
                child: const Text('Could not load attendance. Retry'),
              ));
            }
            final rows = snapshot.data!;
            if (rows.isEmpty) return const Center(child: Text('No classes in this period.'));
            final done = rows.where((r) => r['state'] == 'Final').toList();
            final count = done.where((r) => r['attended'] == 1).length;
            return ListView.builder(
              itemCount: rows.length + 1,
              itemBuilder: (context, index) {
                if (index == 0) {
                  return ListTile(
                    title: Text(done.isEmpty ? 'No finalized classes' :
                      '${(count * 100 / done.length).round()}% attendance'),
                    subtitle: Text('$count of ${done.length} finalized classes attended'),
                  );
                }
                final row = rows[index - 1];
                return ListTile(
                  title: Text(row['subject']),
                  subtitle: Text(row['class_date'] ?? row['started'].substring(0, 10)),
                  trailing: Text(row['status']),
                );
              },
            );
          },
        )),
      ]),
    )),
  );
}
