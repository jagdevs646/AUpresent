import 'package:material_ui/material_ui.dart';

typedef Period = Map<String, dynamic>;

class TeachingNow extends StatefulWidget {
  const TeachingNow({
    super.key,
    required this.period,
    required this.busy,
    required this.onStart,
  });
  final Period period;
  final bool busy;
  final void Function(Period, int?) onStart;
  @override
  State<TeachingNow> createState() => _TeachingNowState();
}

class _TeachingNowState extends State<TeachingNow> {
  String count = '';
  @override
  Widget build(BuildContext context) {
    final p = widget.period;
    final active = p['meeting'] != null;
    final number = int.tryParse(count);
    final valid =
        count.isEmpty || (number != null && number > 0 && number <= 2147483647);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              "${active ? p['phase'] : 'Teaching now'} · ${p['slot']} – ${p['until']}",
            ),
            const SizedBox(height: 8),
            Text(
              p['subject'],
              style: Theme.of(context).textTheme.headlineSmall,
            ),
            Text(
              "${p['code']} · Section ${p['section']} · ${p['kind']} · ${p['room']}",
            ),
            const SizedBox(height: 16),
            if (!active)
              TextField(
                keyboardType: TextInputType.number,
                decoration: InputDecoration(
                  labelText: 'Headcount (optional)',
                  errorText: valid ? null : 'Enter a positive whole number',
                ),
                onChanged: (text) => setState(() => count = text.trim()),
              ),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: widget.busy || !valid
                  ? null
                  : () => widget.onStart(p, number),
              child: Text(active ? 'View session' : 'Start attendance'),
            ),
          ],
        ),
      ),
    );
  }
}
