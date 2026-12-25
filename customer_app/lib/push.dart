import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/material.dart';
import 'api.dart';

final messengerKey = GlobalKey<ScaffoldMessengerState>();

class Push {
  static bool _listening = false;

  static Future<void> register() async {
    try {
      final fcm = FirebaseMessaging.instance;
      await fcm.requestPermission();
      final token = await fcm.getToken();
      if (token != null) await Api.call('/devices', body: {'token': token});
      if (_listening) return;
      _listening = true;
      // Android does not show a system notification while the app is open.
      FirebaseMessaging.onMessage.listen((m) => messengerKey.currentState
          ?.showSnackBar(SnackBar(content: Text(m.notification?.body ?? 'Order updated'))));
      fcm.onTokenRefresh.listen((t) async {
        if (Api.signedIn) await Api.call('/devices', body: {'token': t});
      });
    } catch (e) {
      debugPrint('Push setup failed: $e');
    }
  }

  static Future<void> unregister() async {
    try {
      final token = await FirebaseMessaging.instance.getToken();
      if (token != null) await Api.call('/devices/remove', body: {'token': token});
    } catch (e) {
      debugPrint('Push removal failed: $e');
    }
  }
}
