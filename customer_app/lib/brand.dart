import 'dart:async';
import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';
import 'theme.dart';

/// Slanted ARRIVAL wordmark: speed lines, letters rushing in, then the dot lands.
class Wordmark extends StatelessWidget {
  const Wordmark({super.key});
  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
        tween: Tween(begin: 0, end: 1),
        duration: const Duration(milliseconds: 1100),
        builder: (context, v, _) {
          double at(double from) => Curves.easeOutBack.transform(((v - from) / 0.45).clamp(0.0, 1.0));
          Widget slide(double from, Widget child) => Opacity(
              opacity: ((v - from) * 4).clamp(0.0, 1.0),
              child: Transform.translate(offset: Offset((at(from) - 1) * 60, 0), child: child));
          Widget line(double w) => Container(
              width: w, height: 5, margin: const EdgeInsets.symmetric(vertical: 3.5),
              decoration: BoxDecoration(color: turmeric, borderRadius: BorderRadius.circular(3)));
          final style = GoogleFonts.exo2(fontSize: 46, height: 1, fontWeight: FontWeight.w900, fontStyle: FontStyle.italic, color: Colors.white);
          return FittedBox(
            fit: BoxFit.scaleDown,
            child: Row(mainAxisSize: MainAxisSize.min, children: [
              slide(0.05, Transform(
                  transform: Matrix4.skewX(-0.25),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.end, children: [line(22), line(34), line(16)]))),
              const SizedBox(width: 10),
              for (var i = 0; i < 7; i++) slide(i * 0.06, Text('ARRIVAL'[i], style: style)),
              const SizedBox(width: 6),
              Transform.translate(
                offset: Offset(0, 14 - 40 * (1 - at(0.55))),
                child: Opacity(
                    opacity: v > 0.55 ? 1 : 0,
                    child: const CircleAvatar(radius: 5.5, backgroundColor: turmeric)),
              ),
            ]),
          );
        },
      );
}

/// Shown after the server verifies a payment; returns to order details after 3 seconds.
class SuccessScreen extends StatefulWidget {
  const SuccessScreen({super.key, required this.outlet, required this.time});
  final String outlet, time;
  @override
  State<SuccessScreen> createState() => _SuccessState();
}

class _SuccessState extends State<SuccessScreen> with SingleTickerProviderStateMixin {
  late final AnimationController c = AnimationController(vsync: this, duration: const Duration(milliseconds: 1400))..forward();
  Timer? timer;

  @override
  void initState() {
    super.initState();
    timer = Timer(const Duration(seconds: 3), () {
      if (mounted) Navigator.pop(context);
    });
  }

  @override
  void dispose() {
    timer?.cancel();
    c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final rise = CurvedAnimation(parent: c, curve: const Interval(0.35, 1, curve: Curves.easeOutCubic));
    return Scaffold(
      backgroundColor: green,
      body: Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          ScaleTransition(
            scale: CurvedAnimation(parent: c, curve: const Interval(0, 0.7, curve: Curves.elasticOut)),
            child: const CircleAvatar(radius: 70, backgroundColor: turmeric, child: Icon(Icons.check_rounded, size: 88, color: ink)),
          ),
          const SizedBox(height: 32),
          FadeTransition(
            opacity: rise,
            child: SlideTransition(
              position: Tween(begin: const Offset(0, 0.4), end: Offset.zero).animate(rise),
              child: Column(children: [
                const Text('Payment successful', style: TextStyle(fontSize: 28, fontWeight: FontWeight.bold, color: Colors.white)),
                const SizedBox(height: 8),
                Text('${widget.outlet}\nPickup at ${widget.time}', textAlign: TextAlign.center, style: const TextStyle(fontSize: 18, color: Colors.white)),
              ]),
            ),
          ),
        ]),
      ),
    );
  }
}
