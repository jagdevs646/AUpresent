import 'dart:io';
import 'dart:convert';

import 'package:rollcall/evidence.dart';

void main() {
  final device = Installation(randomBytes(32));
  stdout.write(jsonEncode(device.sign({'register': 'sample'})));
}
