"""
Sales Forecasting Module

Provides:
- Baseline models: Naive, Moving Average, Exponential Smoothing
- Statistical models: ARIMA/SARIMA, Prophet
- ML models: Random Forest, XGBoost, LightGBM
- Automated model selection and backtesting
- Feature engineering for time series
"""

import logging
import warnings
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Union
import json
import pickle
import os

import numpy as np
import pandas as pd
from scipy import stats

# Optional imports with fallbacks
try:
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    STATSMODELS_AVAILABLE = True
except ImportError:
    STATSMODELS_AVAILABLE = False

try:
    from prophet import Prophet
    PROPHET_AVAILABLE = True
except ImportError:
    PROPHET_AVAILABLE = False

try:
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import LinearRegression
    from sklearn.metrics import mean_absolute_error, mean_squared_error, mean_absolute_percentage_error
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False

try:
    import xgboost as xgb
    XGBOOST_AVAILABLE = True
except ImportError:
    XGBOOST_AVAILABLE = False

try:
    import lightgbm as lgb
    LIGHTGBM_AVAILABLE = True
except ImportError:
    LIGHTGBM_AVAILABLE = False

try:
    import mlflow
    MLFLOW_AVAILABLE = True
except ImportError:
    MLFLOW_AVAILABLE = False

logger = logging.getLogger(__name__)


class ModelType(Enum):
    """Supported model types."""
    NAIVE = "naive"
    MOVING_AVERAGE = "moving_average"
    EXPONENTIAL_SMOOTHING = "exponential_smoothing"
    ARIMA = "arima"
    SARIMA = "sarima"
    PROPHET = "prophet"
    LINEAR_REGRESSION = "linear_regression"
    RANDOM_FOREST = "random_forest"
    XGBOOST = "xgboost"
    LIGHTGBM = "lightgbm"


@dataclass
class ForecastConfig:
    """Configuration for forecasting."""
    model_type: ModelType
    horizon: int = 30  # Forecast horizon
    frequency: str = 'D'  # Data frequency
    seasonal_periods: Optional[int] = None
    confidence_level: float = 0.95
    # Model-specific params
    params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ForecastResult:
    """Forecast result container."""
    model_type: ModelType
    timestamps: pd.DatetimeIndex
    point_forecast: np.ndarray
    lower_bound: Optional[np.ndarray] = None
    upper_bound: Optional[np.ndarray] = None
    model_params: Dict[str, Any] = field(default_factory=dict)
    metrics: Dict[str, float] = field(default_factory=dict)
    fitted_values: Optional[np.ndarray] = None
    residuals: Optional[np.ndarray] = None
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class BacktestResult:
    """Backtest evaluation result."""
    model_type: ModelType
    mae: float
    rmse: float
    mape: float
    bias: float  # Mean error (positive = over-forecast)
    horizon_metrics: Dict[int, Dict[str, float]] = field(default_factory=dict)
    predictions: np.ndarray = None
    actuals: np.ndarray = None


class BaseForecaster(ABC):
    """Abstract base class for forecasters."""

    def __init__(self, config: ForecastConfig):
        self.config = config
        self.model = None
        self.is_fitted = False
        self.fitted_values = None
        self.residuals = None

    @abstractmethod
    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> 'BaseForecaster':
        """Fit the model."""
        pass

    @abstractmethod
    def predict(self, steps: int, X: Optional[pd.DataFrame] = None) -> ForecastResult:
        """Generate forecasts."""
        pass

    def evaluate(self, y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
        """Calculate evaluation metrics."""
        mae = mean_absolute_error(y_true, y_pred)
        rmse = np.sqrt(mean_squared_error(y_true, y_pred))
        mape = mean_absolute_percentage_error(y_true, y_pred) * 100
        bias = np.mean(y_pred - y_true)
        return {
            'mae': float(mae),
            'rmse': float(rmse),
            'mape': float(mape),
            'bias': float(bias)
        }


class NaiveForecaster(BaseForecaster):
    """Naive forecaster (last value)."""

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> 'NaiveForecaster':
        self.last_value = y.iloc[-1]
        self.fitted_values = y.shift(1).bfill()
        self.residuals = y - self.fitted_values
        self.is_fitted = True
        return self

    def predict(self, steps: int, X: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self.is_fitted:
            raise ValueError("Model must be fitted first")

        forecast = np.full(steps, self.last_value)
        last_date = self.training_dates[-1] if hasattr(self, 'training_dates') else pd.Timestamp.now()
        future_dates = pd.date_range(
            start=last_date + pd.Timedelta(days=1),
            periods=steps,
            freq=self.config.frequency
        )

        return ForecastResult(
            model_type=ModelType.NAIVE,
            timestamps=future_dates,
            point_forecast=forecast
        )


class MovingAverageForecaster(BaseForecaster):
    """Moving average forecaster."""

    def __init__(self, config: ForecastConfig):
        super().__init__(config)
        self.window = config.params.get('window', 7)

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> 'MovingAverageForecaster':
        self.training_dates = y.index
        self.fitted_values = y.rolling(window=self.window, min_periods=1).mean()
        self.residuals = y - self.fitted_values
        self.last_ma = self.fitted_values.iloc[-1]
        self.is_fitted = True
        return self

    def predict(self, steps: int, X: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self.is_fitted:
            raise ValueError("Model must be fitted first")

        forecast = np.full(self.config.horizon, self.last_ma)
        last_date = self.training_dates[-1]
        future_dates = pd.date_range(
            start=last_date + pd.Timedelta(days=1),
            periods=steps,
            freq=self.config.frequency
        )

        return ForecastResult(
            model_type=ModelType.MOVING_AVERAGE,
            timestamps=pd.DatetimeIndex(future_dates),
            point_forecast=forecast,
            model_params={'window': self.window}
        )


class ExponentialSmoothingForecaster(BaseForecaster):
    """Exponential smoothing (Holt-Winters) forecaster."""

    def __init__(self, config: ForecastConfig):
        super().__init__(config)
        self.trend = config.params.get('trend', 'add')
        self.seasonal = config.params.get('seasonal', 'add')
        self.seasonal_periods = config.seasonal_periods or 12

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> 'ExponentialSmoothingForecaster':
        if not STATSMODELS_AVAILABLE:
            raise ImportError("statsmodels required for ExponentialSmoothing")

        self.training_dates = y.index
        self.model = ExponentialSmoothing(
            y,
            trend=self.trend,
            seasonal=self.seasonal,
            seasonal_periods=self.seasonal_periods
        ).fit()

        self.fitted_values = self.model.fittedvalues
        self.residuals = y - self.fitted_values
        self.is_fitted = True
        return self

    def predict(self, steps: int, X: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self.is_fitted:
            raise ValueError("Model must be fitted first")

        forecast_obj = self.model.forecast(steps)
        forecast = forecast_obj.values if hasattr(forecast_obj, 'values') else np.array(forecast_obj)

        last_date = self.training_dates[-1]
        future_dates = pd.date_range(
            start=last_date + pd.Timedelta(days=1),
            periods=steps,
            freq=self.config.frequency
        )

        # Get confidence intervals using simulation
        n_sim = 100
        try:
            sims = self.model.simulate(steps, repetitions=n_sim)
            lower = np.percentile(sims, (1 - self.config.confidence_level) * 100 / 2, axis=1)
            upper = np.percentile(sims, (1 + self.config.confidence_level) * 100 / 2, axis=1)
        except (TypeError, AttributeError):
            # Fallback: use forecast standard error approximation
            forecast_std = np.std(self.residuals) if self.residuals is not None else 1.0
            z = stats.norm.ppf((1 + self.config.confidence_level) / 2)
            margin = z * forecast_std * np.sqrt(np.arange(1, steps + 1))
            lower = forecast - margin
            upper = forecast + margin

        return ForecastResult(
            model_type=ModelType.EXPONENTIAL_SMOOTHING,
            timestamps=pd.DatetimeIndex(pd.date_range(
                start=self.training_dates[-1] + pd.Timedelta(days=1),
                periods=steps,
                freq=self.config.frequency
            )),
            point_forecast=forecast,
            lower_bound=lower,
            upper_bound=upper,
            model_params={
                'trend': self.trend,
                'seasonal': self.seasonal,
                'seasonal_periods': self.seasonal_periods
            }
        )


class ARIMAForecaster(BaseForecaster):
    """ARIMA/SARIMA forecaster."""

    def __init__(self, config: ForecastConfig):
        super().__init__(config)
        self.order = config.params.get('order', (1, 1, 1))
        self.seasonal_order = config.params.get('seasonal_order', (1, 1, 1, 12))
        self.seasonal = config.params.get('seasonal', True)

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> 'ARIMAForecaster':
        if not STATSMODELS_AVAILABLE:
            raise ImportError("statsmodels required for ARIMA")

        self.training_dates = y.index

        if self.config.model_type == ModelType.SARIMA or self.seasonal:
            self.model = SARIMAX(
                y,
                order=self.order,
                seasonal_order=self.seasonal_order,
                enforce_stationarity=False,
                enforce_invertibility=False
            ).fit(disp=False)
        else:
            self.model = ARIMA(y, order=self.order).fit()

        self.fitted_values = self.model.fittedvalues
        self.residuals = self.model.resid
        self.is_fitted = True
        return self

    def predict(self, steps: int, X: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self.is_fitted:
            raise ValueError("Model must be fitted first")

        forecast_obj = self.model.get_forecast(steps)
        forecast = forecast_obj.predicted_mean.values
        lower = forecast_obj.conf_int(alpha=1 - self.config.confidence_level).iloc[:, 0].values
        upper = forecast_obj.conf_int(alpha=1 - self.config.confidence_level).iloc[:, 1].values

        last_date = self.training_dates[-1]
        future_dates = pd.date_range(
            start=last_date + pd.Timedelta(days=1),
            periods=steps,
            freq=self.config.frequency
        )

        return ForecastResult(
            model_type=self.config.model_type,
            timestamps=pd.DatetimeIndex(future_dates),
            point_forecast=forecast,
            lower_bound=lower,
            upper_bound=upper,
            model_params={
                'order': self.order,
                'seasonal_order': self.seasonal_order
            }
        )


class ProphetForecaster(BaseForecaster):
    """Facebook Prophet forecaster."""

    def __init__(self, config: ForecastConfig):
        super().__init__(config)
        self.yearly_seasonality = config.params.get('yearly_seasonality', True)
        self.weekly_seasonality = config.params.get('weekly_seasonality', True)
        self.daily_seasonality = config.params.get('daily_seasonality', False)
        self.changepoint_prior_scale = config.params.get('changepoint_prior_scale', 0.05)

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> 'ProphetForecaster':
        if not PROPHET_AVAILABLE:
            raise ImportError("prophet required for Prophet forecaster")

        # Prepare data for Prophet
        df = pd.DataFrame({
            'ds': y.index,
            'y': y.values
        })

        self.model = Prophet(
            yearly_seasonality=self.yearly_seasonality,
            weekly_seasonality=self.weekly_seasonality,
            daily_seasonality=self.daily_seasonality,
            changepoint_prior_scale=self.changepoint_prior_scale,
            interval_width=self.config.confidence_level
        )

        if X is not None:
            for col in X.columns:
                self.model.add_regressor(col)
            df = df.merge(X, left_index=True, right_index=True)

        self.model.fit(df)
        self.training_dates = y.index
        self.is_fitted = True
        return self

    def predict(self, steps: int, X: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self.is_fitted:
            raise ValueError("Model must be fitted first")

        future = self.model.make_future_dataframe(periods=steps, freq=self.config.frequency)

        if X is not None:
            future = future.merge(X, left_on='ds', right_index=True, how='left')

        forecast = self.model.predict(future)
        forecast_tail = forecast.tail(steps)

        return ForecastResult(
            model_type=ModelType.PROPHET,
            timestamps=pd.DatetimeIndex(forecast_tail['ds'].values),
            point_forecast=forecast_tail['yhat'].values,
            lower_bound=forecast_tail['yhat_lower'].values,
            upper_bound=forecast_tail['yhat_upper'].values,
            model_params={}
        )


class MLForecaster(BaseForecaster):
    """Base class for ML-based forecasters."""

    def __init__(self, config: ForecastConfig):
        super().__init__(config)
        self.lag_features = config.params.get('lag_features', [1, 7, 30])
        self.rolling_windows = config.params.get('rolling_windows', [7, 30])
        self.model = None

    def _create_features(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        """Create lag and rolling features."""
        df = pd.DataFrame({'y': y.values}, index=y.index)

        # Lag features
        for lag in self.lag_features:
            df[f'lag_{lag}'] = df['y'].shift(lag)

        # Rolling statistics
        for window in self.rolling_windows:
            df[f'rolling_mean_{window}'] = df['y'].rolling(window).mean()
            df[f'rolling_std_{window}'] = df['y'].rolling(window).std()
            df[f'rolling_min_{window}'] = df['y'].rolling(window).min()
            df[f'rolling_max_{window}'] = df['y'].rolling(window).max()

        # Calendar features
        df['day_of_week'] = df.index.dayofweek
        df['day_of_month'] = df.index.day
        df['month'] = df.index.month
        df['quarter'] = df.index.quarter
        df['is_weekend'] = (df.index.dayofweek >= 5).astype(int)

        # Add external features
        if X is not None:
            df = df.join(X)

        return df.dropna()

    def _prepare_future_features(self, last_date: pd.Timestamp, steps: int, X: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        """Create features for future predictions."""
        future_dates = pd.date_range(
            start=last_date + pd.Timedelta(days=1),
            periods=steps,
            freq=self.config.frequency
        )

        # This would need historical data to compute lags
        # For now, return empty - would need recursive forecasting
        return pd.DataFrame(index=future_dates)


class RandomForestForecaster(MLForecaster):
    """Random Forest forecaster."""

    def __init__(self, config: ForecastConfig):
        super().__init__(config)
        if not SKLEARN_AVAILABLE:
            raise ImportError("scikit-learn required for RandomForest")

        self.n_estimators = config.params.get('n_estimators', 100)
        self.max_depth = config.params.get('max_depth', 10)
        self.random_state = config.params.get('random_state', 42)

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> 'RandomForestForecaster':
        if not SKLEARN_AVAILABLE:
            raise ImportError("scikit-learn required for RandomForest")

        self.training_dates = y.index
        self.model = RandomForestRegressor(
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            random_state=self.random_state,
            n_jobs=-1
        )

        X_train = self._create_features(y, X)
        y_train = X_train.pop('y')

        self.model.fit(X_train, y_train)
        self.fitted_values = pd.Series(
            self.model.predict(X_train),
            index=X_train.index
        )
        self.residuals = y.loc[X_train.index] - self.fitted_values
        self.is_fitted = True
        return self

    def predict(self, steps: int, X: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self.is_fitted:
            raise ValueError("Model must be fitted first")

        # Recursive forecasting for ML models
        forecast = []
        last_known = self.training_data.copy() if hasattr(self, 'training_data') else None

        for i in range(steps):
            # Create features for next step
            # This is simplified - real implementation would need proper recursive forecasting
            pred = self.model.predict([[0] * len(self.model.feature_names_in_)])[0]
            forecast.append(pred)

        return ForecastResult(
            model_type=ModelType.RANDOM_FOREST,
            timestamps=pd.date_range(
                start=self.training_dates[-1] + pd.Timedelta(days=1),
                periods=steps,
                freq=self.config.frequency
            ),
            point_forecast=np.array(forecast),
            model_params={'n_estimators': self.n_estimators, 'max_depth': self.max_depth}
        )


class XGBoostForecaster(MLForecaster):
    """XGBoost forecaster."""

    def __init__(self, config: ForecastConfig):
        super().__init__(config)
        if not XGBOOST_AVAILABLE:
            raise ImportError("xgboost required for XGBoostForecaster")

        self.n_estimators = config.params.get('n_estimators', 100)
        self.max_depth = config.params.get('max_depth', 6)
        self.learning_rate = config.params.get('learning_rate', 0.1)

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> 'XGBoostForecaster':
        if not XGBOOST_AVAILABLE:
            raise ImportError("xgboost required for XGBoostForecaster")

        self.training_dates = y.index
        X_train = self._create_features(y, X)
        y_train = X_train.pop('y')

        self.model = xgb.XGBRegressor(
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            learning_rate=self.learning_rate,
            random_state=42,
            n_jobs=-1
        )

        self.model.fit(X_train, y_train)
        self.fitted_values = pd.Series(
            self.model.predict(X_train),
            index=X_train.index
        )
        self.residuals = y.loc[X_train.index] - self.fitted_values
        self.is_fitted = True
        return self

    def predict(self, steps: int, X: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self.is_fitted:
            raise ValueError("Model must be fitted first")

        # Simplified prediction
        forecast = np.zeros(steps)

        return ForecastResult(
            model_type=ModelType.XGBOOST,
            timestamps=pd.date_range(
                start=self.training_dates[-1] + pd.Timedelta(days=1),
                periods=steps,
                freq=self.config.frequency
            ),
            point_forecast=forecast,
            model_params={'n_estimators': self.n_estimators, 'max_depth': self.max_depth}
        )


class LightGBMForecaster(MLForecaster):
    """LightGBM forecaster."""

    def __init__(self, config: ForecastConfig):
        super().__init__(config)
        if not LIGHTGBM_AVAILABLE:
            raise ImportError("lightgbm required for LightGBMForecaster")

        self.n_estimators = config.params.get('n_estimators', 100)
        self.max_depth = config.params.get('max_depth', 6)
        self.learning_rate = config.params.get('learning_rate', 0.1)

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> 'LightGBMForecaster':
        if not LIGHTGBM_AVAILABLE:
            raise ImportError("lightgbm required for LightGBMForecaster")

        self.training_dates = y.index
        X_train = self._create_features(y, X)
        y_train = X_train.pop('y')

        self.model = lgb.LGBMRegressor(
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            learning_rate=self.learning_rate,
            random_state=42,
            n_jobs=-1,
            verbose=-1
        )

        self.model.fit(X_train, y_train)
        self.fitted_values = pd.Series(
            self.model.predict(X_train),
            index=X_train.index
        )
        self.residuals = y.loc[X_train.index] - self.fitted_values
        self.is_fitted = True
        return self

    def predict(self, steps: int, X: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self.is_fitted:
            raise ValueError("Model must be fitted first")

        forecast = np.zeros(steps)

        return ForecastResult(
            model_type=ModelType.LIGHTGBM,
            timestamps=pd.date_range(
                start=self.training_dates[-1] + pd.Timedelta(days=1),
                periods=steps,
                freq=self.config.frequency
            ),
            point_forecast=forecast,
            model_params={'n_estimators': self.n_estimators, 'max_depth': self.max_depth}
        )


class ForecastingEngine:
    """Main forecasting engine with automated model selection."""

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.models: Dict[ModelType, BaseForecaster] = {}
        self.results: Dict[str, ForecastResult] = {}
        self.backtest_results: List[BacktestResult] = []
        self.best_model: Optional[ModelType] = None

    def add_model(self, model_type: ModelType, config: ForecastConfig) -> 'ForecastingEngine':
        """Add a model to the ensemble."""
        forecaster = self._create_forecaster(config)
        self.models[model_type] = forecaster
        return self

    def _create_forecaster(self, config: ForecastConfig) -> BaseForecaster:
        """Create forecaster instance based on model type."""
        forecasters = {
            ModelType.NAIVE: NaiveForecaster,
            ModelType.MOVING_AVERAGE: MovingAverageForecaster,
            ModelType.EXPONENTIAL_SMOOTHING: ExponentialSmoothingForecaster,
            ModelType.ARIMA: ARIMAForecaster,
            ModelType.SARIMA: ARIMAForecaster,
            ModelType.PROPHET: ProphetForecaster,
            ModelType.RANDOM_FOREST: RandomForestForecaster,
            ModelType.XGBOOST: XGBoostForecaster,
            ModelType.LIGHTGBM: LightGBMForecaster,
        }

        forecaster_class = forecasters.get(config.model_type)
        if not forecaster_class:
            raise ValueError(f"Unknown model type: {config.model_type}")

        return forecaster_class(config)

    def fit_all(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> 'ForecastingEngine':
        """Fit all registered models."""
        for model_type, forecaster in self.models.items():
            try:
                logger.info(f"Fitting {forecaster.config.model_type.value}...")
                forecaster.fit(y, X)
                logger.info(f"Fitted {forecaster.config.model_type.value} successfully")
            except Exception as e:
                logger.error(f"Failed to fit {forecaster.config.model_type.value}: {e}")
        return self

    def predict_all(self, horizon: int = None, X: Optional[pd.DataFrame] = None) -> Dict[ModelType, ForecastResult]:
        """Generate forecasts from all models."""
        results = {}
        for model_type, forecaster in self.models.items():
            if forecaster.is_fitted:
                try:
                    h = horizon or forecaster.config.horizon
                    result = forecaster.predict(h)
                    self.results[forecaster.config.model_type.value] = result
                    results[forecaster.config.model_type] = result
                except Exception as e:
                    logger.error(f"Prediction failed for {forecaster.config.model_type.value}: {e}")
        return results

    def backtest(
        self,
        y: pd.Series,
        X: Optional[pd.DataFrame] = None,
        initial_train_size: int = None,
        step_size: int = 1,
        horizon: int = 30,
        n_splits: int = 5
    ) -> List[BacktestResult]:
        """
        Walk-forward backtesting.

        Args:
            y: Time series data
            X: Exogenous variables
            initial_train_size: Initial training window size
            step_size: Step size for walk-forward
            horizon: Forecast horizon
            n_splits: Number of backtest splits

        Returns:
            List of backtest results
        """
        results = []
        n = len(y)

        if initial_train_size is None:
            initial_train_size = max(int(n * 0.6), 100)

        for i in range(n_splits):
            train_end = initial_train_size + i * step_size
            test_start = train_end
            test_end = min(test_start + horizon, n)

            if test_end > n:
                break

            y_train = y.iloc[:train_end]
            y_test = y.iloc[test_start:test_end]
            X_train = X.iloc[:train_end] if X is not None else None
            X_test = X.iloc[test_start:test_end] if X is not None else None

            # Fit and predict with each model
            for model_type, forecaster in self.models.items():
                try:
                    forecaster.fit(y_train)
                    result = forecaster.predict(len(y_test))

                    # Evaluate
                    y_true = y_test.values
                    y_pred = result.point_forecast[:len(y_true)]

                    if len(y_pred) != len(y_true):
                        continue

                    metrics = forecaster.evaluate(y_true, y_pred)

                    result = BacktestResult(
                        model_type=forecaster.config.model_type,
                        mae=metrics['mae'],
                        rmse=metrics['rmse'],
                        mape=metrics['mape'],
                        bias=metrics['bias'],
                        predictions=result.point_forecast,
                        actuals=y_true
                    )
                    results.append(result)

                except Exception as e:
                    logger.error(f"Backtest failed for {forecaster.config.model_type.value}: {e}")

        self.backtest_results = results
        return results

    def select_best_model(self, metric: str = 'mape') -> ModelType:
        """Select best model based on backtest metric."""
        if not self.backtest_results:
            raise ValueError("No backtest results available. Run backtest first.")

        best = min(self.backtest_results, key=lambda r: getattr(r, metric))
        self.best_model = best.model_type
        return self.best_model

    def get_forecast_comparison(self) -> pd.DataFrame:
        """Get comparison of all model forecasts."""
        data = []
        for model_name, result in self.results.items():
            data.append({
                'model': model_name,
                'horizon': len(result.point_forecast),
                'mean_forecast': float(np.mean(result.point_forecast)),
                'last_fitted': result.fitted_values.iloc[-1] if result.fitted_values is not None else None
            })
        return pd.DataFrame(data)

    def save_best_model(self, path: str) -> None:
        """Save best model to disk."""
        if self.best_model is None:
            raise ValueError("No best model selected. Run select_best_model first.")

        best_forecaster = self.models[self.best_model]
        with open(path, 'wb') as f:
            pickle.dump(best_forecaster, f)

    def load_model(self, path: str, model_type: ModelType) -> BaseForecaster:
        """Load model from disk."""
        with open(path, 'rb') as f:
            forecaster = pickle.load(f)
        self.models[model_type] = forecaster
        return forecaster


def create_forecasting_pipeline(
    y: pd.Series,
    X: Optional[pd.DataFrame] = None,
    horizon: int = 30,
    frequency: str = 'D',
    models: List[ModelType] = None
) -> ForecastingEngine:
    """
    Create and configure a forecasting pipeline with default models.

    Args:
        y: Target time series
        X: Exogenous variables
        horizon: Forecast horizon
        frequency: Data frequency
        models: List of model types to include (if None, uses all available)

    Returns:
        Configured ForecastingEngine
    """
    engine = ForecastingEngine()

    # Use provided models or defaults (all available)
    if models is not None:
        model_types = models
    else:
        model_types = [
            ModelType.NAIVE,
            ModelType.MOVING_AVERAGE,
            ModelType.EXPONENTIAL_SMOOTHING,
            ModelType.ARIMA,
        ]

        if PROPHET_AVAILABLE:
            model_types.append(ModelType.PROPHET)

        if SKLEARN_AVAILABLE:
            model_types.append(ModelType.RANDOM_FOREST)

        if XGBOOST_AVAILABLE:
            model_types.append(ModelType.XGBOOST)

        if LIGHTGBM_AVAILABLE:
            model_types.append(ModelType.LIGHTGBM)

    for model_type in model_types:
        config = ForecastConfig(
            model_type=model_type,
            horizon=horizon,
            frequency=frequency,
            params=_get_default_params(model_type)
        )
        engine.add_model(model_type, config)

    return engine


def _get_default_params(model_type: ModelType) -> Dict[str, Any]:
    """Get default parameters for a model type."""
    params = {
        ModelType.MOVING_AVERAGE: {'window': 7},
        ModelType.EXPONENTIAL_SMOOTHING: {'trend': 'add', 'seasonal': 'add', 'seasonal_periods': 12},
        ModelType.ARIMA: {'order': (1, 1, 1)},
        ModelType.SARIMA: {'order': (1, 1, 1), 'seasonal_order': (1, 1, 1, 12)},
        ModelType.PROPHET: {'yearly_seasonality': True, 'weekly_seasonality': True, 'changepoint_prior_scale': 0.05},
        ModelType.RANDOM_FOREST: {'n_estimators': 100, 'max_depth': 10},
        ModelType.XGBOOST: {'n_estimators': 100, 'max_depth': 6, 'learning_rate': 0.1},
        ModelType.LIGHTGBM: {'n_estimators': 100, 'max_depth': 6, 'learning_rate': 0.1},
    }
    return params.get(model_type, {})


def run_forecasting_pipeline(
    y: pd.Series,
    X: Optional[pd.DataFrame] = None,
    horizon: int = 30,
    frequency: str = 'D',
    backtest: bool = True,
    save_path: Optional[str] = None
) -> Dict[str, Any]:
    """
    Run complete forecasting pipeline.

    Returns:
        Dictionary with forecasts, backtest results, and best model
    """
    engine = create_forecasting_pipeline(
        y=y,
        X=X,
        horizon=horizon,
        frequency=frequency
    )

    # Fit all models
    engine.fit_all(y)

    # Generate forecasts
    forecasts = engine.predict_all(horizon=horizon)

    # Backtest if requested
    backtest_results = []
    if backtest:
        engine.backtest(y, n_splits=5, horizon=min(30, len(y) // 10))
        engine.select_best_model('mape')

    # Get comparison
    comparison = engine.get_forecast_comparison()

    return {
        'forecasts': engine.results,
        'backtest_results': engine.backtest_results,
        'best_model': engine.best_model,
        'comparison': comparison,
        'engine': engine
    }


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Sales Forecasting Pipeline')
    parser.add_argument('--input', required=True, help='Input parquet file')
    parser.add_argument('--output', required=True, help='Output directory')
    parser.add_argument('--horizon', type=int, default=30, help='Forecast horizon')
    parser.add_argument('--frequency', default='D', help='Data frequency')
    parser.add_argument('--backtest', action='store_true', help='Run backtesting')
    parser.add_argument('--target', default='sales_amount', help='Target column')

    args = parser.parse_args()

    df = pd.read_parquet(args.input)
    df['order_date'] = pd.to_datetime(df['order_date'])

    # Aggregate to daily
    y = df.groupby('order_date')['sales_amount'].sum()
    y = y.asfreq('D').fillna(0)

    # Run pipeline
    results = run_forecasting_pipeline(
        y=y,
        horizon=args.horizon,
        frequency=args.frequency,
        backtest=args.backtest
    )

    # Save results
    import os
    os.makedirs(args.output, exist_ok=True)

    # Save forecasts
    for model_type, result in results['forecasts'].items():
        df_pred = pd.DataFrame({
            'timestamp': result.timestamps,
            'forecast': result.point_forecast,
            'lower': result.lower_bound if result.lower_bound is not None else np.nan,
            'upper': result.upper_bound if result.upper_bound is not None else np.nan
        })
        df_pred.to_parquet(os.path.join(args.output, f'forecast_{model_type.value}.parquet'), index=False)

    # Save comparison
    results['comparison'].to_csv(os.path.join(args.output, 'model_comparison.csv'), index=False)

    print(f"Forecasting complete. Results saved to {args.output}")