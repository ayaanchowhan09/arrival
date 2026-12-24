import 'package:flutter/material.dart';
import 'api.dart';
import 'screens.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Api.restore();
  runApp(MaterialApp(
    title: 'Arrival',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF123C32), secondary: const Color(0xFFF2B705)),
    ),
    home: Api.signedIn ? const HomeScreen() : const LoginScreen(),
  ));
}
