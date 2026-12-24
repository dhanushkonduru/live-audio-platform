import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:device_info_plus/device_info_plus.dart';
import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:livekit_client/livekit_client.dart';

const apiBase = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://127.0.0.1:8000',
);
const store = FlutterSecureStorage();

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  var bypassVoiceProcessing = false;
  if (!kIsWeb && Platform.isIOS) {
    final device = await DeviceInfoPlugin().iosInfo;
    bypassVoiceProcessing = !device.isPhysicalDevice;
    debugPrint(
      'iOS physical device: ${device.isPhysicalDevice}; bypass voice processing: $bypassVoiceProcessing',
    );
  }
  await LiveKitClient.initialize(bypassVoiceProcessing: bypassVoiceProcessing);
  runApp(const AudioApp());
}

class AudioApp extends StatelessWidget {
  const AudioApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'Relay Audio',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(
        seedColor: const Color(0xff155e52),
        brightness: Brightness.light,
      ),
      scaffoldBackgroundColor: const Color(0xfff5f6f3),
      cardTheme: const CardThemeData(
        color: Colors.white,
        elevation: 0,
        margin: EdgeInsets.zero,
      ),
    ),
    home: const AuthGate(),
  );
}

class Api {
  static String? token;
  static Future<void> Function()? onUnauthorized;
  static Uri uri(String path) => Uri.parse('$apiBase$path');
  static Future<dynamic> call(
    String method,
    String path, {
    Map<String, dynamic>? body,
    bool auth = true,
  }) async {
    final headers = <String, String>{'Content-Type': 'application/json'};
    if (auth && token != null) headers['Authorization'] = 'Bearer $token';
    final request = switch (method) {
      'GET' => http.get(uri(path), headers: headers),
      _ => http.post(uri(path), headers: headers, body: jsonEncode(body ?? {})),
    };
    final response = await request.timeout(const Duration(seconds: 15));
    if (response.statusCode < 200 || response.statusCode >= 300) {
      if (response.statusCode == 401 && auth && token != null) {
        await onUnauthorized?.call();
        throw Exception('Your session expired. Please sign in again.');
      }
      String message = 'Request failed (${response.statusCode})';
      try {
        message = jsonDecode(response.body)['detail']?.toString() ?? message;
      } catch (_) {}
      throw Exception(message);
    }
    return response.body.isEmpty ? null : jsonDecode(response.body);
  }
}

class AuthGate extends StatefulWidget {
  const AuthGate({super.key});
  @override
  State<AuthGate> createState() => _AuthGateState();
}

class _AuthGateState extends State<AuthGate> {
  Map<String, dynamic>? user;
  bool loading = true;
  @override
  void initState() {
    super.initState();
    Api.onUnauthorized = signOut;
    _restore();
  }

  Future<void> _restore() async {
    try {
      Api.token = await store.read(key: 'access_token');
      final saved = await store.read(key: 'user');
      if (Api.token != null && saved != null) {
        user = jsonDecode(saved);
      }
    } catch (_) {
      // Let the user reach sign-in if this build has no usable Keychain entitlement.
      Api.token = null;
      user = null;
    }
    if (mounted) setState(() => loading = false);
  }

  Future<void> signedIn(Map<String, dynamic> result) async {
    Api.token = result['access_token'];
    user = Map<String, dynamic>.from(result['user']);
    try {
      await store.write(key: 'access_token', value: Api.token);
      await store.write(key: 'user', value: jsonEncode(user));
    } catch (_) {
      // Unsigned simulator builds may not have a Keychain access group. Keep this session in memory.
    }
    if (mounted) setState(() {});
  }

  Future<void> signOut() async {
    Api.token = null;
    user = null;
    try {
      await store.deleteAll();
    } catch (_) {}
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) => loading
      ? const Scaffold(body: Center(child: CircularProgressIndicator()))
      : user == null
      ? LoginScreen(onSignedIn: signedIn)
      : user!['role'] == 'admin'
      ? AdminScreen(user: user!, onSignOut: signOut)
      : BroadcasterScreen(user: user!, onSignOut: signOut);
}

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, required this.onSignedIn});
  final Future<void> Function(Map<String, dynamic>) onSignedIn;
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final email = TextEditingController(),
      password = TextEditingController(),
      name = TextEditingController();
  bool register = false, busy = false;
  String? error;
  Future<void> submit() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final result = await Api.call(
        'POST',
        register ? '/auth/register' : '/auth/login',
        auth: false,
        body: {
          'email': email.text.trim(),
          'password': password.text,
          if (register) 'display_name': name.text.trim(),
        },
      );
      await widget.onSignedIn(Map<String, dynamic>.from(result));
    } catch (e) {
      setState(() => error = e.toString().replaceFirst('Exception: ', ''));
    }
    if (mounted) setState(() => busy = false);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 460),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  width: 56,
                  height: 56,
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.primary,
                    borderRadius: BorderRadius.circular(18),
                  ),
                  child: const Icon(
                    Icons.graphic_eq_rounded,
                    color: Colors.white,
                    size: 30,
                  ),
                ),
                const SizedBox(height: 28),
                Text(
                  register
                      ? 'Create broadcaster account'
                      : 'Live audio, simply.',
                  style: Theme.of(context).textTheme.headlineMedium
                      ?.copyWith(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 8),
                Text(
                  register
                      ? 'Create an account to start sharing your microphone.'
                      : 'Sign in to broadcast or monitor your assigned team.',
                  style: Theme.of(context).textTheme.bodyLarge
                      ?.copyWith(color: Colors.black54),
                ),
                const SizedBox(height: 30),
                if (register) ...[
                  TextField(
                    controller: name,
                    textCapitalization: TextCapitalization.words,
                    decoration: const InputDecoration(
                      labelText: 'Your name',
                      prefixIcon: Icon(Icons.person_outline),
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 14),
                ],
                TextField(
                  controller: email,
                  keyboardType: TextInputType.emailAddress,
                  autocorrect: false,
                  decoration: const InputDecoration(
                    labelText: 'Email',
                    prefixIcon: Icon(Icons.mail_outline),
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 14),
                TextField(
                  controller: password,
                  obscureText: true,
                  decoration: InputDecoration(
                    labelText: 'Password',
                    helperText: register ? 'Use at least 10 characters' : null,
                    prefixIcon: const Icon(Icons.lock_outline),
                    border: const OutlineInputBorder(),
                  ),
                  onSubmitted: (_) => submit(),
                ),
                if (error != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Text(
                      error!,
                      style: const TextStyle(color: Colors.red),
                    ),
                  ),
                const SizedBox(height: 22),
                SizedBox(
                  width: double.infinity,
                  height: 52,
                  child: FilledButton(
                    onPressed: busy ? null : submit,
                    child: busy
                        ? const SizedBox(
                            width: 20,
                            height: 20,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : Text(register ? 'Create account' : 'Sign in'),
                  ),
                ),
                const SizedBox(height: 10),
                Center(
                  child: TextButton(
                    onPressed: busy
                        ? null
                        : () => setState(() {
                            register = !register;
                            error = null;
                          }),
                    child: Text(
                      register
                          ? 'Already have an account? Sign in'
                          : 'New broadcaster? Create account',
                    ),
                  ),
                ),
                const SizedBox(height: 18),
                const Text(
                  'Administrators are created by the project owner from the backend command line.',
                  style: TextStyle(color: Colors.black54, fontSize: 12),
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}

class BroadcasterScreen extends StatefulWidget {
  const BroadcasterScreen({
    super.key,
    required this.user,
    required this.onSignOut,
  });
  final Map<String, dynamic> user;
  final Future<void> Function() onSignOut;
  @override
  State<BroadcasterScreen> createState() => _BroadcasterScreenState();
}

class _BroadcasterScreenState extends State<BroadcasterScreen> {
  Room? room;
  Timer? heartbeat;
  bool live = false, busy = false;
  String? error;
  Future<void> toggle() async {
    var startRequested = false;
    Room? pendingRoom;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      if (!live) {
        final data = Map<String, dynamic>.from(
          await Api.call('POST', '/broadcast/start'),
        );
        startRequested = true;
        final next = Room();
        pendingRoom = next;
        await next.connect(
          data['livekit_url'],
          data['token'],
          connectOptions: const ConnectOptions(autoSubscribe: false),
        );
        final allowed = (data['authorized_listener_identities'] as List)
            .cast<String>();
        next.localParticipant?.setTrackSubscriptionPermissions(
          allParticipantsAllowed: false,
          trackPermissions: allowed
              .map((id) => ParticipantTrackPermission(id, true, null))
              .toList(),
        );
        await next.localParticipant?.setMicrophoneEnabled(true);
        room = next;
        pendingRoom = null;
        live = true;
        startRequested = false;
        heartbeat?.cancel();
        heartbeat = Timer.periodic(const Duration(seconds: 15), (_) async {
          try {
            await Api.call('POST', '/broadcast/heartbeat');
          } catch (_) {}
        });
      } else {
        heartbeat?.cancel();
        try {
          await Api.call('POST', '/broadcast/stop');
        } finally {
          await room?.disconnect();
          room = null;
          live = false;
        }
      }
    } catch (e) {
      heartbeat?.cancel();
      await pendingRoom?.disconnect();
      if (startRequested) {
        try {
          await Api.call('POST', '/broadcast/stop');
        } catch (_) {
          // The API closes the database session before attempting room cleanup.
        }
      }
      error = e.toString().replaceFirst('Exception: ', '');
    }
    if (mounted) setState(() => busy = false);
  }

  @override
  void dispose() {
    heartbeat?.cancel();
    room?.disconnect();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('Relay Audio'),
      actions: [
        IconButton(
          tooltip: 'Sign out',
          onPressed: widget.onSignOut,
          icon: const Icon(Icons.logout),
        ),
      ],
    ),
    body: ListView(
      padding: const EdgeInsets.all(20),
      children: [
        Text(
          'Broadcaster',
          style: Theme.of(context).textTheme.labelLarge?.copyWith(
            color: Theme.of(context).colorScheme.primary,
            fontWeight: FontWeight.bold,
          ),
        ),
        const SizedBox(height: 6),
        Text(
          'Hi, ${widget.user['display_name']}',
          style: Theme.of(context).textTheme.headlineMedium
              ?.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 24),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(
                      live ? Icons.sensors : Icons.mic_none,
                      color: live
                          ? Colors.red
                          : Theme.of(context).colorScheme.primary,
                    ),
                    const SizedBox(width: 10),
                    Text(
                      live ? 'You’re live' : 'Ready to broadcast',
                      style: Theme.of(context).textTheme.titleLarge
                          ?.copyWith(fontWeight: FontWeight.w600),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Text(
                  live
                      ? 'Your microphone is streaming securely to assigned administrators.'
                      : 'When you start, assigned administrators can listen in real time.',
                  style: const TextStyle(color: Colors.black54),
                ),
                const SizedBox(height: 24),
                SizedBox(
                  width: double.infinity,
                  height: 54,
                  child: FilledButton.icon(
                    style: live
                        ? FilledButton.styleFrom(
                            backgroundColor: const Color(0xffa32929),
                          )
                        : null,
                    onPressed: busy ? null : toggle,
                    icon: Icon(live ? Icons.stop_circle_outlined : Icons.mic),
                    label: Text(live ? 'Stop broadcast' : 'Start broadcast'),
                  ),
                ),
              ],
            ),
          ),
        ),
        if (error != null)
          Padding(
            padding: const EdgeInsets.only(top: 14),
            child: Text(error!, style: const TextStyle(color: Colors.red)),
          ),
        const SizedBox(height: 18),
        const _TipCard(
          icon: Icons.shield_outlined,
          title: 'Private by design',
          body: 'Only administrators assigned to your account receive permission to subscribe to your audio.',
        ),
      ],
    ),
  );
}

class AdminScreen extends StatefulWidget {
  const AdminScreen({super.key, required this.user, required this.onSignOut});
  final Map<String, dynamic> user;
  final Future<void> Function() onSignOut;
  @override
  State<AdminScreen> createState() => _AdminScreenState();
}

class _AdminScreenState extends State<AdminScreen> {
  List<Map<String, dynamic>> people = [], directory = [];
  Room? room;
  String? listeningName, error;
  bool loading = true, busy = false;
  @override
  void initState() {
    super.initState();
    refresh();
  }

  Future<void> refresh() async {
    try {
      final a = await Api.call('GET', '/users/online') as List;
      final b = await Api.call('GET', '/users/directory') as List;
      if (mounted) {
        setState(() {
          people = a.map((x) => Map<String, dynamic>.from(x)).toList();
          directory = b.map((x) => Map<String, dynamic>.from(x)).toList();
          loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          error = e.toString().replaceFirst('Exception: ', '');
          loading = false;
        });
      }
    }
  }

  Future<void> assign() async {
    final assigned = people.map((p) => p['id']).toSet();
    final choices = directory
        .where((p) => !assigned.contains(p['id']))
        .toList();
    if (choices.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'No unassigned broadcasters. They can create an account first.',
          ),
        ),
      );
      return;
    }
    final choice = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (context) => SimpleDialog(
        title: const Text('Assign broadcaster'),
        children: choices
            .map(
              (p) => SimpleDialogOption(
                onPressed: () => Navigator.pop(context, p),
                child: ListTile(
                  title: Text(p['display_name']),
                  subtitle: Text(p['email']),
                ),
              ),
            )
            .toList(),
      ),
    );
    if (choice == null) return;
    try {
      await Api.call(
        'POST',
        '/users/assign',
        body: {'broadcaster_id': choice['id']},
      );
      await refresh();
    } catch (e) {
      setState(() => error = e.toString());
    }
  }

  Future<void> listen(Map<String, dynamic> person) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await room?.disconnect();
      room = null;
      if (listeningName != null) await Api.call('POST', '/listen/stop');
      listeningName = null;
      final data = Map<String, dynamic>.from(
        await Api.call('POST', '/listen/${person['id']}'),
      );
      final next = Room();
      await next.connect(data['livekit_url'], data['token']);
      room = next;
      listeningName = person['display_name'];
    } catch (e) {
      error = e.toString().replaceFirst('Exception: ', '');
    }
    if (mounted) setState(() => busy = false);
  }

  Future<void> stopListening() async {
    await room?.disconnect();
    room = null;
    try {
      await Api.call('POST', '/listen/stop');
    } catch (_) {}
    if (mounted) setState(() => listeningName = null);
  }

  @override
  void dispose() {
    room?.disconnect();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('Relay Audio'),
      actions: [
        IconButton(
          tooltip: 'Refresh',
          onPressed: refresh,
          icon: const Icon(Icons.refresh),
        ),
        IconButton(
          tooltip: 'Sign out',
          onPressed: widget.onSignOut,
          icon: const Icon(Icons.logout),
        ),
      ],
    ),
    body: RefreshIndicator(
      onRefresh: refresh,
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Text(
            'ADMIN CONSOLE',
            style: Theme.of(context).textTheme.labelLarge?.copyWith(
              color: Theme.of(context).colorScheme.primary,
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            'Team audio',
            style: Theme.of(context).textTheme.headlineMedium
                ?.copyWith(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 4),
          Text(
            'Signed in as ${widget.user['display_name']}',
            style: const TextStyle(color: Colors.black54),
          ),
          const SizedBox(height: 22),
          if (listeningName != null)
            Card(
              color: const Color(0xffe8f2ee),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Row(
                  children: [
                    const Icon(Icons.graphic_eq, color: Color(0xff155e52)),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        'Listening to $listeningName',
                        style: const TextStyle(fontWeight: FontWeight.w600),
                      ),
                    ),
                    TextButton(
                      onPressed: busy ? null : stopListening,
                      child: const Text('Stop'),
                    ),
                  ],
                ),
              ),
            ),
          Row(
            children: [
              Expanded(
                child: Text(
                  'Assigned broadcasters',
                  style: Theme.of(context).textTheme.titleLarge
                      ?.copyWith(fontWeight: FontWeight.w700),
                ),
              ),
              IconButton(
                onPressed: assign,
                icon: const Icon(Icons.person_add_alt_1),
                tooltip: 'Assign broadcaster',
              ),
            ],
          ),
          const SizedBox(height: 10),
          if (loading)
            const Padding(
              padding: EdgeInsets.all(32),
              child: Center(child: CircularProgressIndicator()),
            )
          else if (people.isEmpty)
            const _TipCard(
              icon: Icons.people_outline,
              title: 'No broadcasters assigned',
              body: 'Tap the person icon to assign someone in your organization. They need to create an account first.',
            )
          else
            ...people.map(
              (p) => Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: _BroadcasterTile(
                  person: p,
                  isListening: listeningName == p['display_name'],
                  busy: busy,
                  onListen: () => listen(p),
                ),
              ),
            ),
          if (error != null)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Text(error!, style: const TextStyle(color: Colors.red)),
            ),
        ],
      ),
    ),
  );
}

class _BroadcasterTile extends StatelessWidget {
  const _BroadcasterTile({
    required this.person,
    required this.isListening,
    required this.busy,
    required this.onListen,
  });
  final Map<String, dynamic> person;
  final bool isListening, busy;
  final VoidCallback onListen;
  @override
  Widget build(BuildContext context) {
    final live = person['status'] == 'broadcasting';
    return Card(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        child: Row(
          children: [
            CircleAvatar(
              backgroundColor: live
                  ? const Color(0xffe4f3e9)
                  : const Color(0xffeeeeec),
              child: Icon(
                live ? Icons.graphic_eq : Icons.mic_off_outlined,
                color: live ? const Color(0xff217448) : Colors.black45,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    person['display_name'],
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  Text(
                    live ? 'Broadcasting now' : 'Offline',
                    style: TextStyle(
                      color: live ? const Color(0xff217448) : Colors.black54,
                      fontSize: 13,
                    ),
                  ),
                ],
              ),
            ),
            if (live)
              FilledButton.tonalIcon(
                onPressed: busy || isListening ? null : onListen,
                icon: Icon(
                  isListening ? Icons.volume_up : Icons.headphones,
                  size: 18,
                ),
                label: Text(isListening ? 'Listening' : 'Listen'),
              ),
          ],
        ),
      ),
    );
  }
}

class _TipCard extends StatelessWidget {
  const _TipCard({required this.icon, required this.title, required this.body});
  final IconData icon;
  final String title, body;
  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: Theme.of(context).colorScheme.primary),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 4),
                Text(body, style: const TextStyle(color: Colors.black54)),
              ],
            ),
          ),
        ],
      ),
    ),
  );
}
