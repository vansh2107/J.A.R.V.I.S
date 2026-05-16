import os
import json
import time
import re
import sys
import logging
import requests
import urllib.parse
import subprocess
import threading
import datetime
from datetime import datetime, timedelta
import psutil
import pygetwindow as gw
import pyautogui
import pyperclip
import win32gui
from typing import Optional, Dict, Any, List, Tuple
import itertools
from utilities.colors import Colors
from modules.action_context import action_ctx, ActionType, PendingAction

class DataAnalyzer:
    """Loads CSV/Excel files, generates insights, charts, and linear predictions.
    
    All methods are static and return clean data — no side effects except
    writing the chart PNG to disk.
    """

    # ── File loading ──────────────────────────────────────────────────────────

    @staticmethod
    def load_file(file_path: str):
        """Load a CSV or Excel file into a DataFrame.
        
        Returns:
            (DataFrame, None)  on success
            (None, error_str)  on failure
        """
        if not _DATA_LIBS_AVAILABLE:
            return None, "Data analysis libraries not installed. Run: pip install pandas matplotlib scikit-learn openpyxl"

        if not os.path.exists(file_path):
            return None, f"File not found: {file_path}"

        ext = os.path.splitext(file_path)[1].lower()
        try:
            if ext == ".csv":
                df = pd.read_csv(file_path)
            elif ext in (".xlsx", ".xls"):
                df = pd.read_excel(file_path)
            else:
                return None, f"Unsupported format '{ext}'. Use .csv or .xlsx"

            if df.empty:
                return None, "File loaded but contains no data."

            return df, None
        except Exception as e:
            return None, f"Could not read file: {e}"

    # ── Insights ──────────────────────────────────────────────────────────────

    @staticmethod
    def analyze(df):
        """Generate summary insights from a DataFrame.
        
        Returns:
            (insights_list, numeric_cols_list)
        """
        rows, cols = df.shape
        numeric_cols = df.select_dtypes(include=np.number).columns.tolist()

        insights = []
        insights.append(f"Dataset: {rows} rows, {cols} columns.")

        missing = df.isnull().sum().sum()
        if missing:
            insights.append(f"Missing values: {missing} cells across the dataset.")

        if numeric_cols:
            for col in numeric_cols:
                avg     = round(df[col].mean(), 2)
                max_val = df[col].max()
                min_val = df[col].min()
                insights.append(f"{col}: avg={avg}, max={max_val}, min={min_val}")
        else:
            insights.append("No numeric columns found for statistical analysis.")

        return insights, numeric_cols

    # ── Chart generation ──────────────────────────────────────────────────────

    @staticmethod
    def generate_chart(df, numeric_cols: list, filename: str = "chart.png") -> str:
        """Plot the first numeric column as a line chart and save to PNG.
        
        Returns:
            filename on success, None if no numeric data.
        """
        if not numeric_cols:
            return None

        col = numeric_cols[0]
        try:
            plt.figure(figsize=(10, 4))
            df[col].plot(color="#00bfff", linewidth=1.5)
            plt.title(f"{col} — Trend", fontsize=13)
            plt.xlabel("Index")
            plt.ylabel(col)
            plt.tight_layout()
            plt.savefig(filename, dpi=100)
            plt.close()
            return filename
        except Exception as e:
            logging.debug(f"DataAnalyzer chart error: {e}")
            return None

    # ── Linear prediction ─────────────────────────────────────────────────────

    @staticmethod
    def predict(df, numeric_cols: list):
        """Fit a simple linear regression on the first numeric column and
        predict the next value (index = len(series)).
        
        Returns:
            Predicted float rounded to 2 dp, or None if insufficient data.
        """
        if not numeric_cols:
            return None

        col = numeric_cols[0]
        y = df[col].dropna().values

        if len(y) < 5:
            return None

        X = np.arange(len(y)).reshape(-1, 1)
        model = LinearRegression()
        model.fit(X, y)
        next_val = model.predict([[len(y)]])[0]
        return round(float(next_val), 2)
