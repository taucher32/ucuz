import 'dart:async';
import 'dart:io';
import 'package:flutter/foundation.dart';
import 'api.dart';

class BackendService {
  BackendService._();

  static Process? _process;
  static Future<bool>? _startupFuture;

  static bool get _canAutoStart {
    if (kIsWeb) return false;
    return Platform.isWindows || Platform.isLinux || Platform.isMacOS;
  }

  static Future<bool> ensureAvailable(ApiClient apiClient) async {
    if (await apiClient.isHealthy()) {
      return true;
    }
    if (!_canAutoStart || !_isLocalApi(apiClient.baseUrl)) {
      return false;
    }
    _startupFuture ??= _startBackendAndWait(apiClient);
    try {
      return await _startupFuture!;
    } finally {
      _startupFuture = null;
    }
  }

  static bool _isLocalApi(String baseUrl) {
    final uri = Uri.tryParse(baseUrl);
    final host = uri?.host ?? '';
    return host == '127.0.0.1' || host == 'localhost';
  }

  static Future<bool> _startBackendAndWait(ApiClient apiClient) async {
    final root = _findProjectRoot();
    final python = root == null ? null : _findPythonExecutable(root);
    if (root == null || python == null) {
      return false;
    }

    if (_process == null) {
      try {
        _process = await Process.start(
          python,
          const [
            '-m',
            'uvicorn',
            'yemek_mobil.app:app',
            '--host',
            '127.0.0.1',
            '--port',
            '8000',
          ],
          workingDirectory: root.path,
          runInShell: false,
        );
        unawaited(_process!.stdout.drain<void>());
        unawaited(_process!.stderr.drain<void>());
        unawaited(
          _process!.exitCode.whenComplete(() {
            _process = null;
          }),
        );
      } catch (_) {
        _process = null;
        return false;
      }
    }

    for (var i = 0; i < 20; i++) {
      if (await apiClient.isHealthy()) {
        return true;
      }
      await Future<void>.delayed(const Duration(milliseconds: 500));
    }
    return false;
  }

  static Directory? _findProjectRoot() {
    final candidates = <Directory>{
      Directory.current,
      File(Platform.resolvedExecutable).parent,
    };

    for (final start in candidates) {
      Directory current = start;
      for (var i = 0; i < 8; i++) {
        if (File(
          '${current.path}${Platform.pathSeparator}yemek_mobil${Platform.pathSeparator}app.py',
        ).existsSync()) {
          return current;
        }
        final parent = current.parent;
        if (parent.path == current.path) {
          break;
        }
        current = parent;
      }
    }
    return null;
  }

  static String? _findPythonExecutable(Directory root) {
    final sep = Platform.pathSeparator;
    final candidates = <String>[
      '${root.path}$sep'
          'yemek_mobil$sep'
          'venv$sep'
          'Scripts$sep'
          'python.exe',
      '${root.path}$sep.venv$sep' 'Scripts$sep' 'python.exe',
      '${root.path}$sep' 'venv$sep' 'Scripts$sep' 'python.exe',
    ];

    for (final path in candidates) {
      if (File(path).existsSync()) {
        return path;
      }
    }
    return null;
  }
}
