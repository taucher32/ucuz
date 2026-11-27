import 'package:flutter_bloc/flutter_bloc.dart';
import '../api.dart';
import '../backend_service.dart';
import '../supabase_service.dart';
import 'search_event.dart';
import 'search_state.dart';

class SearchBloc extends Bloc<SearchEvent, SearchState> {
  final ApiClient apiClient;

  SearchBloc({required this.apiClient}) : super(SearchState.initial()) {
    on<LoadPopular>(_onLoadPopular);
    on<BackendStatusRequested>(_onBackendStatusRequested);
    on<SearchSubmitted>(_onSearchSubmitted);
  }

  Future<void> _onLoadPopular(
      LoadPopular event, Emitter<SearchState> emit) async {
    try {
      final items = await SupabaseService.fetchPopularPrices(limit: 8);
      emit(state.copyWith(popular: items));
    } catch (_) {
      // ignore popular errors
    }
  }

  Future<void> _onBackendStatusRequested(
    BackendStatusRequested event,
    Emitter<SearchState> emit,
  ) async {
    emit(state.copyWith(checkingBackend: true));
    final isHealthy = await BackendService.ensureAvailable(apiClient);
    emit(
      state.copyWith(
        checkingBackend: false,
        backendReady: isHealthy,
        error: isHealthy
            ? ''
            : 'Arama servisi baslatilamadi. Backend dosyalari veya Python ortami eksik olabilir.',
      ),
    );
  }

  Future<void> _onSearchSubmitted(
      SearchSubmitted event, Emitter<SearchState> emit) async {
    if (event.query.isEmpty || event.city.isEmpty) return;

    if (!state.backendReady) {
      emit(state.copyWith(checkingBackend: true));
      final isHealthy = await BackendService.ensureAvailable(apiClient);
      if (!isHealthy) {
        emit(
          state.copyWith(
            checkingBackend: false,
            backendReady: false,
            loading: false,
            error:
                'Arama servisi baslatilamadi. Backend dosyalari veya Python ortami eksik olabilir.',
          ),
        );
        return;
      }
      emit(state.copyWith(
          checkingBackend: false, backendReady: true, error: ''));
    }

    emit(state.copyWith(loading: true, error: '', results: []));
    try {
      final res = await apiClient.search(
        query: event.query,
        city: event.city,
        sortBy: event.sortBy,
        userLat: event.userLat,
        userLon: event.userLon,
      );
      emit(state.copyWith(loading: false, results: res.all));
    } catch (e) {
      final isHealthy = await apiClient.isHealthy();
      emit(
        state.copyWith(
          loading: false,
          checkingBackend: false,
          backendReady: isHealthy,
          error: e.toString(),
        ),
      );
    }
  }
}
