import 'package:equatable/equatable.dart';
import '../models.dart';

class SearchState extends Equatable {
  final bool loading;
  final bool checkingBackend;
  final bool backendReady;
  final String error;
  final List<ResultItem> results;
  final List<PopularPriceItem> popular;

  const SearchState({
    required this.loading,
    required this.checkingBackend,
    required this.backendReady,
    required this.error,
    required this.results,
    required this.popular,
  });

  factory SearchState.initial() => const SearchState(
        loading: false,
        checkingBackend: true,
        backendReady: false,
        error: '',
        results: [],
        popular: [],
      );

  SearchState copyWith({
    bool? loading,
    bool? checkingBackend,
    bool? backendReady,
    String? error,
    List<ResultItem>? results,
    List<PopularPriceItem>? popular,
  }) {
    return SearchState(
      loading: loading ?? this.loading,
      checkingBackend: checkingBackend ?? this.checkingBackend,
      backendReady: backendReady ?? this.backendReady,
      error: error ?? this.error,
      results: results ?? this.results,
      popular: popular ?? this.popular,
    );
  }

  @override
  List<Object?> get props =>
      [loading, checkingBackend, backendReady, error, results, popular];
}
