import 'package:flutter/material.dart';

import '../../app.dart';

class SubscriptionScreen extends StatelessWidget {
  const SubscriptionScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      backgroundColor: labBlack,
      title: const Text(
        'POKER TRAINER / INTERNAL',
        style: TextStyle(fontSize: 11, letterSpacing: 1.5),
      ),
    ),
    body: const Center(
      child: Padding(
        padding: EdgeInsets.all(28),
        child: Text(
          'Firebase and store purchases are disabled in this internal sideload build.',
          textAlign: TextAlign.center,
          style: TextStyle(color: labMuted, height: 1.5),
        ),
      ),
    ),
  );
}
