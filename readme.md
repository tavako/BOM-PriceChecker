# BOM Price Checker & Smart Routing Tool

A desktop application built with Python and Tkinter that automates component price scraping from Findchips. It analyzes your Bill of Materials (BOM) Excel sheets, factors in real-time global stock tier pricing, and applies a smart greedy algorithm with logistics penalty constraints to optimize parts sourcing.

## Features

- **Smart BOM Parsing**: Automatically scans your input Excel sheet to find `Part Number`, `QTY`, and optional `Footprint`/`Package` columns without requiring a rigid template.
- **Global Distributor Database**: Includes over 40 major distributors classified by region (US, EU, CN, GLOBAL) and authorization status (Authorized vs. Independent).
- **Advanced Greedy Routing Engine**:
  - Calculates complex tier pricing (volume price breaks).
  - Simulates regional delivery/shipping fees to find the true lowest cost.
  - Enforces hard limits on the maximum number of distinct distributors allowed to minimize operational friction.
  - Automatically optimizes generic passive component volumes (over-buying to hit Minimum Order Quantities (MOQs) if it reduces the total cost).
- **Detailed Production Cost Reports**: Generates a clean Excel spreadsheet output featuring full breakdowns, per-board calculations, partial fulfillment logging, and a list of missing or out-of-stock items.

---

## Prerequisites

Before running the application, ensure you have Python installed, along with the required libraries. 

Install dependencies via `pip`:

```bash
pip install pandas openpyxl beautifulsoup4 curl_cffi