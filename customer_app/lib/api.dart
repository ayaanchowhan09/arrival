import 'dart:convert';
import 'package:google_sign_in/google_sign_in.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'config.dart';

class ApiError implements Exception {
  ApiError(this.message);
  final String message;
  @override
  String toString() => message;
}

class Api {
  static String? _access, _refresh;
  static const _timeout = Duration(seconds: 15);
  static bool get signedIn => _refresh != null;

  static Future<void> restore() async {
    _refresh = (await SharedPreferences.getInstance()).getString('refresh');
  }

  static bool _googleReady = false;
  static Future<void> _auth(String path, Map<String, String> body) async {
    final res = await http
        .post(Uri.parse('$supabaseUrl/auth/v1/$path'),
            headers: {'apikey': supabaseKey, 'Content-Type': 'application/json'}, body: jsonEncode(body))
        .timeout(_timeout);
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    if (res.statusCode >= 300) throw ApiError('${data['msg'] ?? data['error_description'] ?? 'Sign in failed'}');
    if (data['access_token'] == null) throw ApiError('Check your email to confirm, then sign in.');
    _access = data['access_token'] as String;
    _refresh = data['refresh_token'] as String;
    await (await SharedPreferences.getInstance()).setString('refresh', _refresh!);
  }

  static Future<void> signIn(String email, String password) =>
      _auth('token?grant_type=password', {'email': email, 'password': password});
  static Future<void> signUp(String email, String password) =>
      _auth('signup', {'email': email, 'password': password});

  static Future<void> signInGoogle() async {
    if (googleWebClientId.isEmpty) throw ApiError('Google sign-in is not set up yet.');
    try {
      if (!_googleReady) {
        await GoogleSignIn.instance.initialize(serverClientId: googleWebClientId);
        _googleReady = true;
      }
      final account = await GoogleSignIn.instance.authenticate();
      final idToken = account.authentication.idToken;
      if (idToken == null) throw ApiError('Google sign-in failed');
      await _auth('token?grant_type=id_token', {'provider': 'google', 'id_token': idToken});
    } on GoogleSignInException catch (e) {
      throw ApiError('Google sign-in failed: ${e.code.name}');
    }
  }

  static Future<void> signOut() async {
    _access = _refresh = null;
    await (await SharedPreferences.getInstance()).remove('refresh');
  }

  static Future<dynamic> call(String path, {Object? body, String? key, bool retry = true}) async {
    final req = http.Request(body == null ? 'GET' : 'POST', Uri.parse('$apiUrl$path'));
    req.headers['Content-Type'] = 'application/json';
    if (_access != null) req.headers['Authorization'] = 'Bearer $_access';
    if (key != null) req.headers['Idempotency-Key'] = key;
    if (body != null) req.body = jsonEncode(body);
    final res = await http.Response.fromStream(await req.send().timeout(_timeout));
    // 401 = expired token, 403 = no token yet after an app restart.
    if ((res.statusCode == 401 || (res.statusCode == 403 && _access == null)) && retry && _refresh != null) {
      await _auth('token?grant_type=refresh_token', {'refresh_token': _refresh!});
      return call(path, body: body, key: key, retry: false);
    }
    final data = res.body.isEmpty ? null : jsonDecode(res.body);
    if (res.statusCode >= 300) {
      final detail = data is Map ? data['detail'] : null;
      throw ApiError(detail is String ? detail : 'Request failed (${res.statusCode})');
    }
    return data;
  }
}
