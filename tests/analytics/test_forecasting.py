"""
Unit tests for Forecasting Module
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

try:
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    STATSMODELS_AVAILABLE = True
except ImportError:
    STATSMODELS_AVAILABLE = False

from analytics.forecasting import (
    ModelType,
    ForecastConfig,
    ForecastResult,
    ForecastingEngine,
    NaiveForecaster,
    MovingAverageForecaster,
    ExponentialSmoothingForecaster,
    ARIMAForecaster,
    ProphetForecaster,
    create_forecasting_pipeline,
    run_forecasting_pipeline
)


@pytest.fixture
def sample_time_series():
    """Generate sample time series data for testing."""
    np.random.seed(42)
    dates = pd.date_range('2022-01-01', periods=500, freq='D')
    # Trend + seasonality + noise
    trend = np.linspace(100, 200, 500)
    seasonality = 20 * np.sin(2 * np.pi * np.arange(500) / 365.25)
    noise = np.random.normal(0, 5, 500)
    values = trend + seasonality + noise
    values = np.maximum(values, 0)  # No negative sales

    return pd.Series(values, index=dates, name='sales')


class TestNaiveForecaster:
    """Tests for NaiveForecaster."""

    def test_fit_and_predict(self, sample_time_series):
        config = ForecastConfig(
            model_type=ModelType.NAIVE,
            horizon=30,
            frequency='D'
        )
        forecaster = NaiveForecaster(config)

        forecaster.fit(sample_time_series)
        assert forecaster.is_fitted

        result = forecaster.predict(30)
        assert isinstance(forecaster.last_value, (int, float))
        assert len(result.point_forecast) == 30
        assert np.all(result.point_forecast == forecaster.last_value)


class TestMovingAverageForecaster:
    """Tests for MovingAverageForecaster."""

    def test_fit_and_predict(self, sample_time_series):
        config = ForecastConfig(
            model_type=ModelType.MOVING_AVERAGE,
            horizon=30,
            frequency='D',
            params={'window': 7}
        )
        forecaster = MovingAverageForecaster(config)

        forecaster.fit(sample_time_series)
        assert forecaster.is_fitted

        result = forecaster.predict(30)
        assert len(result.point_forecast) == 30
        assert np.all(result.point_forecast == forecaster.last_ma)


class TestExponentialSmoothingForecaster:
    """Tests for ExponentialSmoothingForecaster."""

    @pytest.mark.skipif(not STATSMODELS_AVAILABLE, reason="statsmodels not available")
    def test_fit_and_predict(self, sample_time_series):
        config = ForecastConfig(
            model_type=ModelType.EXPONENTIAL_SMOOTHING,
            horizon=30,
            frequency='D',
            params={'trend': 'add', 'seasonal': 'add', 'seasonal_periods': 365}
        )
        forecaster = ExponentialSmoothingForecaster(config)

        forecaster.fit(sample_time_series)
        assert forecaster.is_fitted

        result = forecaster.predict(30)
        assert len(result.point_forecast) == 30
        assert result.lower_bound is not None
        assert result.upper_bound is not None
        assert len(result.lower_bound) == 30


class TestARIMAForecaster:
    """Tests for ARIMAForecaster."""

    @pytest.mark.skipif(not STATSMODELS_AVAILABLE, reason="statsmodels not available")
    def test_fit_and_predict(self, sample_time_series):
        config = ForecastConfig(
            model_type=ModelType.ARIMA,
            horizon=30,
            frequency='D',
            params={'order': (1, 1, 1)}
        )
        forecaster = ARIMAForecaster(config)

        forecaster.fit(sample_time_series)
        assert forecaster.is_fitted

        result = forecaster.predict(30)
        assert len(result.point_forecast) == 30
        assert result.lower_bound is not None
        assert result.upper_bound is not None


class TestForecastingEngine:
    """Tests for ForecastingEngine."""

    @pytest.fixture
    def engine(self):
        return ForecastingEngine()

    def test_add_model(self):
        engine = ForecastingEngine()
        config = ForecastConfig(
            model_type=ModelType.NAIVE,
            horizon=30,
            frequency='D'
        )
        engine.add_model(ModelType.NAIVE, config)
        assert ModelType.NAIVE in engine.models

    def test_fit_all(self, sample_time_series):
        engine = create_forecasting_pipeline(
            y=sample_time_series,
            horizon=30,
            frequency='D',
            models=[ModelType.NAIVE, ModelType.MOVING_AVERAGE]
        )

        engine.fit_all(sample_time_series)
        assert engine.models[ModelType.NAIVE].is_fitted
        assert engine.models[ModelType.MOVING_AVERAGE].is_fitted

    def test_predict_all(self, sample_time_series):
        engine = create_forecasting_pipeline(
            y=sample_time_series,
            horizon=30,
            frequency='D',
            models=[ModelType.NAIVE, ModelType.MOVING_AVERAGE]
        )
        engine.fit_all(sample_time_series)

        results = engine.predict_all(horizon=30)
        assert ModelType.NAIVE in results
        assert ModelType.MOVING_AVERAGE in results
        assert len(results[ModelType.NAIVE].point_forecast) == 30

    def test_backtest(self, sample_time_series):
        engine = create_forecasting_pipeline(
            y=sample_time_series,
            horizon=30,
            frequency='D',
            models=[ModelType.NAIVE, ModelType.MOVING_AVERAGE]
        )

        results = engine.backtest(sample_time_series, n_splits=3, horizon=30)
        assert len(results) > 0

        for result in engine.backtest_results:
            assert result.mae >= 0
            assert result.rmse >= 0
            assert result.mape >= 0

    def test_select_best_model(self, sample_time_series):
        engine = create_forecasting_pipeline(
            y=sample_time_series,
            horizon=30,
            frequency='D',
            models=[ModelType.NAIVE, ModelType.MOVING_AVERAGE]
        )
        engine.backtest(sample_time_series, n_splits=3, horizon=30)

        best = engine.select_best_model('mape')
        assert best in [ModelType.NAIVE, ModelType.MOVING_AVERAGE]

    def test_get_forecast_comparison(self, sample_time_series):
        engine = create_forecasting_pipeline(
            y=sample_time_series,
            horizon=30,
            frequency='D',
            models=[ModelType.NAIVE, ModelType.MOVING_AVERAGE]
        )
        engine.fit_all(sample_time_series)
        engine.predict_all()

        comparison = engine.get_forecast_comparison()
        assert isinstance(comparison, pd.DataFrame)
        assert len(comparison) == 2
        assert 'model' in comparison.columns


class TestForecastingPipeline:
    """Integration tests for the full forecasting pipeline."""

    def test_run_forecasting_pipeline(self, sample_time_series):
        results = run_forecasting_pipeline(
            y=sample_time_series,
            horizon=30,
            frequency='D',
            backtest=True
        )

        assert 'forecasts' in results
        assert 'backtest_results' in results
        assert 'best_model' in results
        assert 'comparison' in results
        assert 'engine' in results

        assert len(results['forecasts']) > 0
        assert len(results['backtest_results']) > 0

    def test_create_forecasting_pipeline(self):
        engine = create_forecasting_pipeline(
            y=pd.Series([1, 2, 3], index=pd.date_range('2024-01-01', periods=3)),
            horizon=30,
            frequency='D'
        )
        assert isinstance(engine, ForecastingEngine)
        assert len(engine.models) > 0


class TestForecastResult:
    """Tests for ForecastResult dataclass."""

    def test_forecast_result_creation(self):
        timestamps = pd.date_range('2024-01-01', periods=5, freq='D')
        forecast = np.array([100, 101, 102, 103, 104])
        lower = np.array([95, 96, 97, 98, 99])
        upper = np.array([105, 106, 107, 108, 109])

        result = ForecastResult(
            model_type=ModelType.NAIVE,
            timestamps=pd.DatetimeIndex(timestamps),
            point_forecast=np.array(forecast),
            lower_bound=np.array(lower),
            upper_bound=np.array(upper),
            model_params={'param': 'value'}
        )

        assert result.model_type == ModelType.NAIVE
        assert len(result.point_forecast) == 5
        assert len(result.timestamps) == 5
        assert result.lower_bound is not None
        assert result.upper_bound is not None


class TestForecastConfig:
    """Tests for ForecastConfig."""

    def test_default_config(self):
        config = ForecastConfig(
            model_type=ModelType.NAIVE,
            horizon=30,
            frequency='D'
        )
        assert config.model_type == ModelType.NAIVE
        assert config.horizon == 30
        assert config.frequency == 'D'
        assert config.confidence_level == 0.95
        assert config.params == {}

    def test_custom_params(self):
        config = ForecastConfig(
            model_type=ModelType.MOVING_AVERAGE,
            horizon=30,
            frequency='D',
            params={'window': 14}
        )
        assert config.params['window'] == 14


if __name__ == '__main__':
    pytest.main([__file__, '-v'])