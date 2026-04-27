# Aviator Real-Time Risk Management Bot

## Overview
This project is an automated, real-time statistical assistant for the Aviator game on SportyBet. 

**Important Note on Prediction:** 
Aviator uses a Provably Fair cryptographic hash function (SHA-512) to generate multipliers. This means **it is mathematically impossible to predict the exact next multiplier**. Past rounds have zero mathematical correlation with future rounds.

Because of this, the bot operates as a **Smart Risk Management Assistant**. Instead of guessing unpredictable numbers, it uses real-time probability math to tell you the optimal cash-out target based on current session volatility and statistical distributions.

## Features
- **CDP Automation**: Bypasses cross-origin iframe restrictions by connecting directly to Chrome DevTools Protocol.
- **Real-Time Overlay**: A draggable, always-on-top transparent window that floats over your game.
- **Probability Engine**: Calculates the exact mathematical survival rate of any multiplier based on the game's ~3% house edge.
- **Volatility Detection**: Adjusts recommendations based on whether the current session is running hot, cold, or experiencing extreme variance.
- **CSV Logging**: Automatically logs all round data (timestamp, multiplier, prediction confidence) to `aviator_data.csv` for personal review.

## Installation & Setup

1. **Install Dependencies**
   Open your terminal and run:
   ```bash
   pip install playwright websockets
   python -m playwright install chromium
   ```

2. **Launch Chrome in Debug Mode**
   - **Crucial Step**: You must close all existing Chrome windows first.
   - Run the `start_chrome.bat` script located in the `Aviator-Backend` folder.
   - This will open a new Chrome window with remote debugging enabled on port 9222.
   - Log into SportyBet and navigate to the Aviator game.

3. **Start the Bot**
   Open a terminal in the `Aviator-Backend` folder and run:
   ```bash
   python bot.py
   ```

## How to Read the Predictions
- **BET / WAIT Signals**: 'WAIT' is triggered when the statistical risk of an immediate crash (e.g., 1.00x) is dangerously high due to extreme volatility. 'BET' means normal mathematical conditions apply.
- **Target (e.g., 1.50x)**: This is the recommended Auto Cash-Out target.
- **Hit Rate / Confidence (e.g., 64%)**: This is the actual mathematical probability that the plane will reach the suggested target, based on the `P(crash > x) ≈ 0.97 / x` formula.

## Architecture
- `Aviator-Backend/bot.py`: The core engine utilizing Playwright for DOM extraction and Tkinter for the UI.
- `Aviator-Backend/start_chrome.bat`: Launcher script to enable Chrome CDP.
- `implementation_guide.md`: Historical design document detailing the transition from the failed Chrome Extension approach to the current Playwright CDP architecture.

## Disclaimer
This software is for educational and risk-management purposes only. It does not guarantee profit. Gambling involves risk, and the house always has a mathematical edge. Never bet more than you can afford to lose.
