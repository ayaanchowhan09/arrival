import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';
import 'push.dart';
import 'theme.dart';
import 'api.dart';
import 'screens.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Firebase.initializeApp();
  await Api.restore();
  runApp(MaterialApp(
    title: 'Arrival',
    scaffoldMessengerKey: messengerKey,
    debugShowCheckedModeBanner: false,
    theme: arrivalTheme(),
    home: Api.signedIn ? const HomeScreen() : const LoginScreen(),
  ));
}
