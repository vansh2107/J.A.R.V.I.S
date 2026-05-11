import 'package:flutter/material.dart';

void main() {
  runApp(const MyApp());
}

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      home: Scaffold(
        backgroundColor: Colors.black,
        body: Center(
          child: Text(
            'JARVIS ONLINE',
            style: TextStyle(
              color: Colors.green,
              fontSize: 30,
            ),
          ),
        ),
      ),
    );
  }
}