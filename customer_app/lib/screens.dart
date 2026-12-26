import 'dart:async';
import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:razorpay_flutter/razorpay_flutter.dart';
import 'api.dart';
import 'push.dart';
import 'theme.dart';
import 'brand.dart';

void _toast(BuildContext c, Object e) =>
    ScaffoldMessenger.of(c).showSnackBar(SnackBar(content: Text(e is ApiError ? e.message : 'Cannot reach the server')));
String _time(BuildContext c, String iso) => TimeOfDay.fromDateTime(DateTime.parse(iso).toLocal()).format(c);
void _go(BuildContext c, Widget page) => Navigator.push(c, MaterialPageRoute(builder: (_) => page));

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginState();
}

class _LoginState extends State<LoginScreen> {
  final email = TextEditingController(), password = TextEditingController();
  bool busy = false;

  Future<void> submit(Future<void> Function(String, String) action) async {
    FocusScope.of(context).unfocus();
    setState(() => busy = true);
    try {
      await action(email.text.trim(), password.text);
      if (!mounted) return;
      Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => const HomeScreen()));
    } catch (e) {
      if (mounted) _toast(context, e);
    }
    if (mounted) setState(() => busy = false);
  }

  Widget field(String label, String hint, TextEditingController controller, {bool secret = false}) {
    OutlineInputBorder border(Color color) =>
        OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide(color: color, width: 2));
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(label, style: const TextStyle(fontWeight: FontWeight.w600, color: ink)),
      const SizedBox(height: 6),
      TextField(
        controller: controller,
        obscureText: secret,
        autocorrect: false,
        textInputAction: secret ? TextInputAction.done : TextInputAction.next,
        keyboardType: secret ? null : TextInputType.emailAddress,
        decoration: InputDecoration(
          hintText: hint,
          hintStyle: const TextStyle(color: Colors.black38),
          filled: true,
          fillColor: paper,
          isDense: true,
          contentPadding: const EdgeInsets.all(16),
          enabledBorder: border(const Color(0xFFECE9F6)),
          focusedBorder: border(green),
        ),
      ),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final rounded = RoundedRectangleBorder(borderRadius: BorderRadius.circular(16));
    // Read above the Scaffold, which hides this value from its body.
    final typing = MediaQuery.viewInsetsOf(context).bottom > 0;
    return Scaffold(
      backgroundColor: green,
      body: SafeArea(
        bottom: false,
        child: LayoutBuilder(
          builder: (context, box) => Column(children: [
            Expanded(
              child: Center(
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      Transform.scale(scale: typing ? 0.8 : 1, child: const Wordmark()),
                      if (!typing) const SizedBox(height: 12),
                      if (!typing) const Text('Order ahead. Skip the queue.', style: TextStyle(color: Colors.white, fontSize: 16)),
                    ]),
                  ),
                ),
              ),
            ),
            TweenAnimationBuilder<double>(
              tween: Tween(begin: 1, end: 0),
              duration: const Duration(milliseconds: 700),
              curve: Curves.easeOutCubic,
              builder: (context, v, child) => FractionalTranslation(translation: Offset(0, v), child: child),
              child: Container(
                constraints: BoxConstraints(maxHeight: box.maxHeight * (typing ? 0.86 : 0.8)),
                decoration: const BoxDecoration(color: Colors.white, borderRadius: BorderRadius.vertical(top: Radius.circular(32))),
                child: ListView(
                  shrinkWrap: true,
                  padding: EdgeInsets.fromLTRB(24, typing ? 18 : 28, 24, 24 + MediaQuery.paddingOf(context).bottom),
                  children: [
                    Text('Welcome back', style: GoogleFonts.spaceGrotesk(fontSize: 24, fontWeight: FontWeight.w700, color: ink)),
                    const SizedBox(height: 16),
                    field('Email', 'you@example.com', email),
                    const SizedBox(height: 16),
                    field('Password', 'Your password', password, secret: true),
                    const SizedBox(height: 20),
                    FilledButton(
                        style: FilledButton.styleFrom(backgroundColor: turmeric, foregroundColor: ink, minimumSize: const Size(64, 56), shape: rounded),
                        onPressed: busy ? null : () => submit(Api.signIn),
                        child: const Text('Sign in', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600))),
                    const SizedBox(height: 8),
                    TextButton(
                        onPressed: busy ? null : () => submit(Api.signUp),
                        child: const Text('New here? Create account', style: TextStyle(fontWeight: FontWeight.w600))),
                    const SizedBox(height: 8),
                    OutlinedButton(
                        style: OutlinedButton.styleFrom(foregroundColor: ink, minimumSize: const Size(64, 52), shape: rounded,
                            side: const BorderSide(color: Color(0xFFECE9F6), width: 2)),
                        onPressed: busy ? null : () => submit((a, b) => Api.signInGoogle()),
                        child: const Text.rich(TextSpan(children: [
                          TextSpan(text: 'G  ', style: TextStyle(color: green, fontWeight: FontWeight.w900)),
                          TextSpan(text: 'Continue with Google', style: TextStyle(fontWeight: FontWeight.w600)),
                        ]))),
                  ],
                ),
              ),
            ),
          ]),
        ),
      ),
    );
  }
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});
  @override
  State<HomeScreen> createState() => _HomeState();
}

class _HomeState extends State<HomeScreen> {
  String search = '';
  late Future<dynamic> outlets = load();
  Future<dynamic> load() => Api.call('/restaurants?q=${Uri.encodeQueryComponent(search)}');

  @override
  void initState() {
    super.initState();
    Push.register();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(backgroundColor: green, foregroundColor: Colors.white, title: const Text('Arrival', style: TextStyle(fontWeight: FontWeight.w900, fontStyle: FontStyle.italic)), actions: [
          IconButton(tooltip: 'My orders', icon: const Icon(Icons.receipt_long), onPressed: () => _go(context, const OrdersScreen())),
          IconButton(
              tooltip: 'Sign out',
              icon: const Icon(Icons.logout),
              onPressed: () async {
                await Push.unregister();
                await Api.signOut();
                if (!context.mounted) return;
                Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => const LoginScreen()));
              }),
        ]),
        body: Column(children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
            decoration: const BoxDecoration(color: green, borderRadius: BorderRadius.vertical(bottom: Radius.circular(28))),
            child: const Text('Order now.\nWalk in, pick up.', style: TextStyle(color: Colors.white, fontSize: 30, height: 1.15, fontWeight: FontWeight.w800)),
          ),
          Padding(
            padding: const EdgeInsets.all(12),
            child: TextField(
              decoration: const InputDecoration(hintText: 'Search outlets', prefixIcon: Icon(Icons.search)),
              onSubmitted: (v) => setState(() {
                search = v;
                outlets = load();
              }),
            ),
          ),
          Expanded(
            child: FutureBuilder(
              future: outlets,
              builder: (context, snap) {
                if (snap.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
                if (snap.hasError) {
                  return Center(child: FilledButton(onPressed: () => setState(() { outlets = load(); }), child: const Text('Cannot connect. Retry')));
                }
                final list = snap.data as List;
                if (list.isEmpty) return const Center(child: Text('No outlets found'));
                return ListView(children: [
                  for (final r in list)
                    Card(
                      margin: const EdgeInsets.fromLTRB(12, 0, 12, 10),
                      child: ListTile(
                        contentPadding: const EdgeInsets.all(12),
                        leading: Monogram(r['name']),
                        title: Text(r['name'], style: const TextStyle(fontWeight: FontWeight.bold)),
                        subtitle: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(r['address'], maxLines: 2, overflow: TextOverflow.ellipsis),
                          OpenBadge(r['accepting_orders']),
                        ]),
                        trailing: const Icon(Icons.chevron_right),
                        enabled: r['accepting_orders'],
                        onTap: () => _go(context, MenuScreen(id: r['id'], name: r['name'])),
                      ),
                    ),
                ]);
              },
            ),
          ),
        ]),
      );
}

class MenuScreen extends StatefulWidget {
  const MenuScreen({super.key, required this.id, required this.name});
  final String id, name;
  @override
  State<MenuScreen> createState() => _MenuState();
}

class _MenuState extends State<MenuScreen> {
  late final Future<dynamic> menu = Api.call('/restaurants/${widget.id}/menu');
  final cart = <String, int>{};
  final prices = <String, int>{};
  DateTime ready = DateTime.now().add(const Duration(minutes: 20));
  String? key; // reused on network retry so the order is not duplicated
  bool busy = false;

  void change(VoidCallback f) => setState(() {
        f();
        key = null;
      });

  Future<void> pickTime() async {
    final t = await showTimePicker(context: context, initialTime: TimeOfDay.fromDateTime(ready));
    if (t == null) return;
    final now = DateTime.now();
    var d = DateTime(now.year, now.month, now.day, t.hour, t.minute);
    if (d.isBefore(now)) d = DateTime(now.year, now.month, now.day + 1, t.hour, t.minute);
    change(() => ready = d);
  }

  Future<void> order(String method) async {
    setState(() => busy = true);
    try {
      final lines = [for (final e in cart.entries) {'item_id': e.key, 'quantity': e.value}];
      if (key == null) {
        final q = await Api.call('/restaurants/${widget.id}/quote',
            body: {'lines': lines, 'requested_ready_at': ready.toUtc().toIso8601String()});
        if (!mounted) return;
        if (q['feasible'] != true) {
          if (q['earliest_ready_at'] == null) throw ApiError('The kitchen is full');
          final earliest = DateTime.parse(q['earliest_ready_at']).toLocal().add(const Duration(minutes: 1));
          final ok = await showDialog<bool>(
              context: context,
              builder: (c) => AlertDialog(
                    title: const Text('That time is not available'),
                    content: Text('Earliest pickup is ${TimeOfDay.fromDateTime(earliest).format(c)}.'),
                    actions: [
                      TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Back')),
                      FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Use this time')),
                    ],
                  ));
          if (ok == true) change(() => ready = earliest);
          if (mounted) setState(() => busy = false);
          return; // the customer presses Place order again to confirm
        }
        key = 'app-${DateTime.now().microsecondsSinceEpoch}';
      }
      final created = await Api.call('/orders', key: '$key-$method', body: {
        'restaurant_id': widget.id,
        'lines': lines,
        'payment_method': method,
        'requested_ready_at': ready.toUtc().toIso8601String(),
      });
      if (!mounted) return;
      Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => OrdersScreen(payId: method == 'online' ? created['id'] : null)));
      return;
    } catch (e) {
      if (e is ApiError) key = null;
      if (mounted) _toast(context, e);
    }
    if (mounted) setState(() => busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final total = cart.entries.fold<int>(0, (s, e) => s + prices[e.key]! * e.value);
    return Scaffold(
      appBar: AppBar(title: Text(widget.name)),
      body: FutureBuilder(
        future: menu,
        builder: (context, snap) {
          if (snap.hasError) return const Center(child: Text('Could not load the menu. Go back and try again.'));
          if (!snap.hasData) return const Center(child: CircularProgressIndicator());
          return ListView(children: [
            for (final i in snap.data as List)
              Card(
                margin: const EdgeInsets.fromLTRB(12, 8, 12, 0),
                child: ListTile(
                contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
                title: Text(i['name'], style: const TextStyle(fontWeight: FontWeight.bold)),
                subtitle: Text(i['available'] ? money(i['price_paise']) : 'Sold out'),
                trailing: !i['available']
                    ? null
                    : Row(mainAxisSize: MainAxisSize.min, children: [
                        if (cart.containsKey(i['id'])) ...[
                          IconButton(
                              tooltip: 'Remove one',
                              icon: const Icon(Icons.remove),
                              onPressed: () => change(() {
                                    final n = cart[i['id']]! - 1;
                                    n == 0 ? cart.remove(i['id']) : cart[i['id']] = n;
                                  })),
                          Text('${cart[i['id']]}'),
                        ],
                        IconButton(
                            tooltip: 'Add one',
                            icon: const Icon(Icons.add),
                            onPressed: () => change(() {
                                  prices[i['id']] = i['price_paise'];
                                  cart[i['id']] = ((cart[i['id']] ?? 0) + 1).clamp(1, 20);
                                })),
                      ]),
              )),
          ]);
        },
      ),
      bottomNavigationBar: cart.isEmpty
          ? null
          : SafeArea(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  Wrap(spacing: 8, children: [
                    for (final m in const [15, 30])
                      ActionChip(label: Text('In $m min'), onPressed: busy ? null : () => change(() => ready = DateTime.now().add(Duration(minutes: m)))),
                  ]),
                  OutlinedButton.icon(onPressed: busy ? null : pickTime, icon: const Icon(Icons.schedule), label: Text('Ready at ${TimeOfDay.fromDateTime(ready).format(context)}')),
                  FilledButton(style: FilledButton.styleFrom(backgroundColor: turmeric, foregroundColor: ink), onPressed: busy ? null : () => order('online'), child: Text('Pay ${money(total)} online')),
                  TextButton(onPressed: busy ? null : () => order('counter'), child: const Text('Pay at counter instead')),
                ]),
              ),
            ),
    );
  }
}

class OrdersScreen extends StatefulWidget {
  const OrdersScreen({super.key, this.payId});
  final String? payId;
  @override
  State<OrdersScreen> createState() => _OrdersState();
}

class _OrdersState extends State<OrdersScreen> {
  List? orders;
  bool offline = false;
  Timer? timer;
  static const labels = {
    'awaiting_acceptance': 'Waiting for the outlet',
    'scheduled': 'Accepted',
    'preparing': 'Being prepared',
    'ready': 'Ready for pickup',
    'payment_pending': 'Payment not completed',
    'refund_pending': 'Refund in progress',
    'refunded': 'Refunded',
    'completed': 'Collected',
    'rejected': 'Rejected by the outlet',
    'cancelled': 'Cancelled',
  };
  final razorpay = Razorpay();
  String? paying;

  Future<void> pay(String id) async {
    try {
      final p = await Api.call('/orders/$id/pay', body: {});
      paying = id;
      razorpay.open({
        'key': p['key_id'],
        'order_id': p['razorpay_order_id'],
        'amount': p['amount'],
        'name': 'Arrival',
      });
    } catch (e) {
      if (mounted) _toast(context, e);
    }
  }

  Future<void> paid(PaymentSuccessResponse r) async {
    final id = paying;
    var verified = false;
    try {
      await Api.call('/orders/$id/verify',
          body: {'razorpay_payment_id': r.paymentId, 'razorpay_signature': r.signature});
      verified = true;
    } catch (e) {
      if (mounted) _toast(context, e);
    }
    await load();
    if (!verified || !mounted) return;
    final found = (orders ?? []).where((o) => o['id'] == id);
    if (found.isEmpty) return;
    await Navigator.push(
        context,
        PageRouteBuilder(
          transitionDuration: const Duration(milliseconds: 300),
          reverseTransitionDuration: const Duration(milliseconds: 600),
          pageBuilder: (c, a, b) => SuccessScreen(outlet: found.first['restaurant'], time: _time(context, found.first['requested_ready_at'])),
          transitionsBuilder: (c, a, b, child) => FadeTransition(opacity: a, child: child),
        ));
  }

  Future<void> check(String id) async {
    try {
      await Api.call('/orders/$id/sync', body: {});
      await load();
    } catch (e) {
      if (mounted) _toast(context, e);
    }
  }

  @override
  void initState() {
    super.initState();
    razorpay.on(Razorpay.EVENT_PAYMENT_SUCCESS, paid);
    razorpay.on(Razorpay.EVENT_PAYMENT_ERROR, (PaymentFailureResponse r) {
      if (mounted) _toast(context, ApiError('Payment not completed. You can try again.'));
    });
    if (widget.payId != null) pay(widget.payId!);
    load();
    timer = Timer.periodic(const Duration(seconds: 5), (_) => load());
  }

  @override
  void dispose() {
    timer?.cancel();
    razorpay.clear();
    super.dispose();
  }

  Future<void> load() async {
    try {
      final data = await Api.call('/orders') as List;
      if (mounted) setState(() { orders = data; offline = false; });
    } catch (_) {
      if (mounted) setState(() => offline = true);
    }
  }

  Future<void> cancel(String id) async {
    try {
      await Api.call('/orders/$id/status', body: {'status': 'cancelled'});
      await load();
    } catch (e) {
      if (mounted) _toast(context, e);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text(offline ? 'My orders (offline)' : 'My orders')),
        body: orders == null
            ? const Center(child: CircularProgressIndicator())
            : ListView(padding: const EdgeInsets.all(12), children: [
                if (orders!.isEmpty) const Text('No orders yet'),
                for (final o in orders!)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text('#${o['id'].substring(0, 6)}  ${o['restaurant']}', style: Theme.of(context).textTheme.titleMedium),
                        Text(labels[o['status']] ?? o['status'], style: Theme.of(context).textTheme.headlineSmall),
                        ProgressTracker(o['status']),
                        Text([for (final i in o['items']) '${i['quantity']} × ${i['name']}'].join(', ')),
                        Text('${money(o['total_paise'])}, requested for ${_time(context, o['requested_ready_at'])}'),
                        if (const ['awaiting_acceptance', 'scheduled', 'preparing'].contains(o['status']) && o['late_min'] >= 5)
                          Text(
                              'Your order may be delayed by about ${o['late_min']} minutes because of high demand. New estimate: ${_time(context, o['estimated_ready_at'])}',
                              style: TextStyle(color: Theme.of(context).colorScheme.error)),
                        if (o['status'] == 'payment_pending')
                          FilledButton(onPressed: () => pay(o['id']), child: const Text('Pay now')),
                        if (o['status'] == 'payment_pending' || o['status'] == 'refund_pending')
                          TextButton(onPressed: () => check(o['id']), child: const Text('Check status')),
                        if (const ['payment_pending', 'awaiting_acceptance', 'scheduled'].contains(o['status']))
                          TextButton(onPressed: () => cancel(o['id']), child: const Text('Cancel order')),
                      ]),
                    ),
                  ),
              ]),
      );
}
