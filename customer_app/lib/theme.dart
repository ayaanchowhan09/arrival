import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

const green = Color(0xFF4B22C4), turmeric = Color(0xFFFFB23E), paper = Color(0xFFF8F7FC), ink = Color(0xFF1C1830);  // brand violet and mango

ThemeData arrivalTheme() => ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: green, primary: green, secondary: turmeric),
      scaffoldBackgroundColor: paper,
      fontFamily: GoogleFonts.inter().fontFamily,
      filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
              minimumSize: const Size(64, 52),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)))),
    );

String money(num paise) => '₹${paise % 100 == 0 ? paise ~/ 100 : (paise / 100).toStringAsFixed(2)}';

class Monogram extends StatelessWidget {
  const Monogram(this.name, {super.key});
  final String name;
  @override
  Widget build(BuildContext context) => Container(
        width: 52,
        height: 52,
        alignment: Alignment.center,
        decoration: BoxDecoration(color: green, borderRadius: BorderRadius.circular(14)),
        child: Text(name.isEmpty ? 'A' : name.substring(0, 1).toUpperCase(),
            style: const TextStyle(color: turmeric, fontSize: 24, fontWeight: FontWeight.bold)),
      );
}

class OpenBadge extends StatelessWidget {
  const OpenBadge(this.open, {super.key});
  final bool open;
  @override
  Widget build(BuildContext context) => Text(open ? '● Taking orders' : '● Closed',
      style: TextStyle(color: open ? const Color(0xFF1B7F4B) : Colors.grey, fontWeight: FontWeight.w600));
}

class ProgressTracker extends StatelessWidget {
  const ProgressTracker(this.status, {super.key});
  final String status;
  static const steps = ['awaiting_acceptance', 'scheduled', 'preparing', 'ready'];
  static const names = ['Placed', 'Accepted', 'Preparing', 'Ready'];

  @override
  Widget build(BuildContext context) {
    final at = status == 'completed' ? 3 : steps.indexOf(status);
    if (at < 0) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Row(children: [
        for (var i = 0; i < 4; i++)
          Expanded(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 3),
              child: Column(children: [
                Container(
                    height: 6,
                    decoration: BoxDecoration(
                        color: i <= at ? turmeric : Colors.black12, borderRadius: BorderRadius.circular(3))),
                const SizedBox(height: 4),
                Text(names[i], style: TextStyle(fontSize: 11, fontWeight: i == at ? FontWeight.bold : FontWeight.normal)),
              ]),
            ),
          ),
      ]),
    );
  }
}
