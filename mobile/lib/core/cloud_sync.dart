import 'api_client.dart';
import 'app_database.dart';

enum CloudMode { checking, online, offline, blocked }

class CloudStatus {
  const CloudStatus({
    required this.mode,
    required this.message,
    this.syncing = false,
    this.lastUpdated,
  });

  const CloudStatus.checking()
    : mode = CloudMode.checking,
      message = 'Checking training cloud…',
      syncing = false,
      lastUpdated = null;

  final CloudMode mode;
  final String message;
  final bool syncing;
  final DateTime? lastUpdated;

  CloudStatus copyWith({
    CloudMode? mode,
    String? message,
    bool? syncing,
    DateTime? lastUpdated,
  }) => CloudStatus(
    mode: mode ?? this.mode,
    message: message ?? this.message,
    syncing: syncing ?? this.syncing,
    lastUpdated: lastUpdated ?? this.lastUpdated,
  );
}

class ReviewSubmission {
  const ReviewSubmission._({this.review, this.failure, required this.queued});

  factory ReviewSubmission.completed(Map<String, dynamic> review) =>
      ReviewSubmission._(review: review, queued: false);

  factory ReviewSubmission.queued(ApiFailure failure) =>
      ReviewSubmission._(failure: failure, queued: true);

  final Map<String, dynamic>? review;
  final ApiFailure? failure;
  final bool queued;
}

class CloudSyncService {
  factory CloudSyncService({
    required CloudApi api,
    required AppDatabase database,
    required void Function(CloudStatus status) onStatus,
    required void Function() onChanged,
  }) => CloudSyncService._(api, database, onStatus, onChanged);

  CloudSyncService._(
    this._api,
    this._database,
    this._onStatus,
    this._onChanged,
  );

  final CloudApi _api;
  final AppDatabase _database;
  final void Function(CloudStatus status) _onStatus;
  final void Function() _onChanged;
  bool _busy = false;

  Future<void> probe() async {
    if (_busy) return;
    try {
      await _api.health();
      _online('Cloud ready');
    } on ApiFailure catch (failure) {
      _failed(failure);
    } catch (_) {
      _failed(_safeServiceFailure);
    }
  }

  Future<ReviewSubmission> submitReview({
    required String handHash,
    required Map<String, dynamic> payload,
  }) async {
    final cached = await _database.cachedReview(handHash);
    if (cached != null) return ReviewSubmission.completed(cached);
    final pending = await _database.pendingReviewForHash(handHash);
    if (pending != null) {
      return ReviewSubmission.queued(
        const ApiFailure(
          kind: ApiFailureKind.offline,
          publicMessage:
              'This saved review is already queued. Use the queue control to retry.',
          retryable: true,
        ),
      );
    }
    try {
      final review = await _api.review(payload);
      await _database.cacheReview(handHash, review);
      _online('Review saved locally');
      _onChanged();
      return ReviewSubmission.completed(review);
    } on ApiFailure catch (failure) {
      await _database.queueReview(hash: handHash, payload: payload);
      final queued = await _database.pendingReviewJobs(force: true);
      final job = queued.where((item) => item.handHash == handHash).firstOrNull;
      if (job != null && job.attempts == 0) {
        await _database.markReviewFailed(job: job, errorCode: failure.code);
      }
      _failed(failure);
      _onChanged();
      return ReviewSubmission.queued(failure);
    }
  }

  Future<int> retryPending({bool force = false}) async {
    if (_busy) return 0;
    final jobs = await _database.pendingReviewJobs(force: force);
    if (jobs.isEmpty) return 0;
    _busy = true;
    _onStatus(
      CloudStatus(
        mode: CloudMode.checking,
        message:
            'Retrying ${jobs.length} saved review${jobs.length == 1 ? '' : 's'}…',
        syncing: true,
        lastUpdated: DateTime.now().toUtc(),
      ),
    );
    var completed = 0;
    try {
      for (final job in jobs) {
        try {
          final review = await _api.review(job.request);
          await _database.completePendingReview(job: job, review: review);
          completed += 1;
        } on ApiFailure catch (failure) {
          await _database.markReviewFailed(job: job, errorCode: failure.code);
          _failed(failure);
          if (failure.kind == ApiFailureKind.offline ||
              failure.kind == ApiFailureKind.timeout) {
            break;
          }
        } catch (_) {
          _failed(_safeServiceFailure);
          break;
        }
      }
      if (completed > 0) {
        _online('$completed queued review${completed == 1 ? '' : 's'} synced');
      }
      return completed;
    } finally {
      _busy = false;
      _onChanged();
    }
  }

  void markOnline([String message = 'Cloud ready']) => _online(message);

  void markFailure(ApiFailure failure) => _failed(failure);

  void _online(String message) {
    _onStatus(
      CloudStatus(
        mode: CloudMode.online,
        message: message,
        lastUpdated: DateTime.now().toUtc(),
      ),
    );
  }

  void _failed(ApiFailure failure) {
    final blocked =
        failure.kind == ApiFailureKind.access ||
        failure.kind == ApiFailureKind.quota ||
        failure.kind == ApiFailureKind.invalid;
    _onStatus(
      CloudStatus(
        mode: blocked ? CloudMode.blocked : CloudMode.offline,
        message: failure.publicMessage,
        lastUpdated: DateTime.now().toUtc(),
      ),
    );
  }
}

const _safeServiceFailure = ApiFailure(
  kind: ApiFailureKind.service,
  publicMessage:
      'Cloud training is temporarily unavailable. Local training remains available.',
  retryable: true,
);

extension _FirstOrNull<T> on Iterable<T> {
  T? get firstOrNull => isEmpty ? null : first;
}
