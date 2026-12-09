"""Interactive Web Dashboard for the Multi-Agent RTL Coder Framework."""

from datetime import datetime
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import threading
from typing import Any, Dict, List
from pydantic import BaseModel

from eda.runner import WSLCommandRunner
from gateway.client import OllamaClient
from gateway.config import config

router = APIRouter(tags=["Dashboard"])

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
  <meta name="color-scheme" content="light only">
  <meta name="theme-color" content="#FFFDFB">
  <link rel="icon" type="image/png" href="/logo.png">
  <title>RTL labs. — Hardware Synthesis &amp; Verification Workbench</title>
  <script src="/rtlModulesCatalog.js"></script>
  <style>
    :root {
      color-scheme: only light;
      forced-color-adjust: none;
      --claude-orange: #FF8000;
      --claude-orange-hover: #E67300;
      --claude-orange-ink: #A84A00;
      --claude-blush: #F6E7DF;
      --claude-brown: #6B4F3B;
      --claude-paper: #FFFDFB;
      --claude-surface: #F3F1EF;
      --claude-border: #E0DAD6;
      --claude-charcoal: #2B2118;
      --claude-taupe: #7A6A5B;
      --claude-mist: #B5A89C;

      --bg: var(--claude-paper);
      --surface: rgba(255, 253, 251, 0.92);
      --surface-raised: var(--claude-surface);
      --surface-hover: var(--claude-blush);
      --border: var(--claude-border);
      --border-strong: rgba(107, 79, 59, 0.28);
      --text-primary: var(--claude-charcoal);
      --text-secondary: var(--claude-taupe);
      --text-muted: var(--claude-taupe);
      --accent: var(--claude-orange);
      --accent-ink: var(--claude-orange-ink);
      --accent-bg: var(--claude-blush);
      --accent-border: rgba(255, 128, 0, 0.55);
      --btn-primary-bg: var(--claude-orange);
      --btn-primary-fg: var(--claude-charcoal);
      --pass: #15803D;
      --pass-bg: #DCFCE7;
      --pass-border: #86EFAC;
      --repair: #9A5B13;
      --repair-bg: #FEF3C7;
      --repair-border: #FCD34D;
      --fail: #B91C1C;
      --fail-bg: #FEE2E2;
      --fail-border: #FCA5A5;
      --float-shadow: 0 14px 34px -10px rgba(43, 33, 24, 0.12), 0 4px 10px -2px rgba(43, 33, 24, 0.06), inset 0 1px 0 rgba(255, 255, 255, 0.92);
      --float-shadow-hover: 0 20px 40px -10px rgba(43, 33, 24, 0.16), 0 8px 16px -4px rgba(43, 33, 24, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.98);
      --float-shadow-sm: 0 6px 16px -4px rgba(43, 33, 24, 0.09), 0 2px 4px -1px rgba(43, 33, 24, 0.05), inset 0 1px 0 rgba(255, 255, 255, 0.88);
      --ease-out: cubic-bezier(0.22, 1, 0.36, 1);
      --font-sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      --font-mono: ui-monospace, "JetBrains Mono", "SF Mono", Consolas, Menlo, monospace;
      --topbar-h: 48px;
      --sidebar-w: 260px;
      --inspector-w: 320px;
    }

    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

    html, body {
      height: 100%;
      height: 100dvh;
      color-scheme: only light;
      forced-color-adjust: none;
      background-color: var(--claude-paper);
      color: var(--text-primary);
      font-family: var(--font-sans);
      font-size: 14px;
      line-height: 1.6;
      -webkit-font-smoothing: antialiased;
      -webkit-text-size-adjust: 100%;
      overflow: hidden;
    }

    body {
      padding: max(12px, env(safe-area-inset-top)) max(12px, env(safe-area-inset-right)) max(12px, env(safe-area-inset-bottom)) max(12px, env(safe-area-inset-left));
      display: flex;
      flex-direction: column;
      gap: 12px;
      position: relative;
    }

    /* Live Animated Engineering Grid Background */
    .bg-grid-layer {
      position: fixed;
      inset: -64px;
      z-index: 0;
      pointer-events: none;
      background-color: var(--claude-paper);
      background-image:
        linear-gradient(to right, rgba(107, 79, 59, 0.10) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(107, 79, 59, 0.10) 1px, transparent 1px),
        linear-gradient(to right, rgba(224, 218, 214, 0.65) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(224, 218, 214, 0.65) 1px, transparent 1px);
      background-size: 64px 64px, 64px 64px, 16px 16px, 16px 16px;
      animation: grid-drift 20s linear infinite;
      will-change: transform;
    }
    .bg-vignette {
      position: fixed;
      inset: 0;
      z-index: 0;
      pointer-events: none;
      background: radial-gradient(circle at 50% 35%, transparent 45%, rgba(246, 231, 223, 0.48) 100%);
    }
    @keyframes grid-drift {
      0% { transform: translate3d(0, 0, 0); }
      100% { transform: translate3d(64px, 64px, 0); }
    }

    ::selection {
      background: rgba(255, 128, 0, 0.25);
      color: var(--claude-charcoal);
    }

    ::-webkit-scrollbar { width: 8px; height: 8px; }
    ::-webkit-scrollbar-track { background: transparent; }
    ::-webkit-scrollbar-thumb {
      background: var(--claude-mist);
      border-radius: 4px;
    }
    ::-webkit-scrollbar-thumb:hover { background: var(--claude-taupe); }

    :focus-visible {
      outline: 2px solid var(--claude-brown);
      outline-offset: 2px;
    }

    button, input, select, textarea {
      font-family: inherit;
      color: inherit;
    }

    /* Slim Floating Top Bar (48px) */
    .topbar {
      height: var(--topbar-h);
      flex-shrink: 0;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 12px;
      background: var(--surface);
      backdrop-filter: blur(10px);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--float-shadow-sm);
      position: relative;
      z-index: 50;
    }
    .topbar-left, .topbar-right {
      display: flex;
      align-items: center;
      gap: 8px;
      position: relative;
    }
    .icon-btn {
      width: 36px;
      height: 36px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      background: transparent;
      border: 1px solid transparent;
      border-radius: 6px;
      color: var(--text-secondary);
      cursor: pointer;
      touch-action: manipulation;
      transition: background-color 160ms var(--ease-out), color 160ms var(--ease-out), border-color 160ms var(--ease-out);
    }
    .icon-btn:hover {
      background: var(--surface-hover);
      color: var(--text-primary);
    }
    .icon-btn:disabled {
      opacity: 0.45;
      cursor: not-allowed;
    }
    .brand {
      display: inline-flex;
      align-items: center;
      gap: 10px;
      padding: 0 4px;
      font-size: 15px;
      font-weight: 600;
      letter-spacing: -0.015em;
      color: var(--text-primary);
    }
    .brand-logo-tile {
      width: 34px;
      height: 34px;
      border-radius: 8px;
      background: #FF8000;
      overflow: hidden;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      box-shadow: 0 3px 10px -2px rgba(255, 128, 0, 0.42), inset 0 1px 0 rgba(255, 255, 255, 0.25);
      flex-shrink: 0;
    }
    .brand-logo-tile img {
      width: 34px;
      height: 34px;
      display: block;
      object-fit: cover;
      transform: scale(1.75);
      transform-origin: 48% 49%;
    }
    .empty-logo-tile {
      width: 68px;
      height: 68px;
      margin: 0 auto 18px;
      border-radius: 16px;
      background: #FF8000;
      overflow: hidden;
      display: flex;
      align-items: center;
      justify-content: center;
      box-shadow: 0 16px 30px -10px rgba(255, 128, 0, 0.45), 0 4px 12px rgba(43, 33, 24, 0.10), inset 0 1px 0 rgba(255, 255, 255, 0.30);
    }
    .empty-logo-tile img {
      width: 68px;
      height: 68px;
      display: block;
      object-fit: cover;
      transform: scale(1.75);
      transform-origin: 48% 49%;
    }

    /* Single Health Indicator & Popover */
    .health-btn {
      min-height: 36px;
      padding: 0 12px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: var(--surface-raised);
      border: 1px solid var(--border);
      border-radius: 999px;
      font-size: 13px;
      font-weight: 500;
      color: var(--text-primary);
      cursor: pointer;
      touch-action: manipulation;
      transition: background-color 160ms var(--ease-out), border-color 160ms var(--ease-out);
    }
    .health-btn:hover {
      background: var(--surface-hover);
      border-color: var(--border-strong);
    }
    .powered-logo {
      height: 22px;
      width: auto;
      object-fit: contain;
      display: block;
      flex-shrink: 0;
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--text-muted);
      flex-shrink: 0;
    }
    .dot.pass { background: var(--pass); }
    .dot.fail { background: var(--fail); }
    .dot.running {
      background: var(--accent);
      animation: dot-pulse 1.5s ease-in-out infinite;
    }
    .dot.repair { background: var(--repair); }

    @keyframes dot-pulse {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.4; transform: scale(0.82); }
    }

    .popover {
      position: absolute;
      top: calc(100% + 8px);
      right: 0;
      width: 280px;
      background: var(--claude-paper);
      border: 1px solid var(--border-strong);
      border-radius: 12px;
      padding: 12px;
      box-shadow: var(--float-shadow-hover);
      z-index: 80;
      transform-origin: top right;
      animation: pop-in 160ms var(--ease-out);
    }
    .popover[hidden] { display: none; }
    @keyframes pop-in {
      from { opacity: 0; transform: translateY(-4px) scale(0.98); }
      to { opacity: 1; transform: translateY(0) scale(1); }
    }
    .popover-title {
      font-size: 13px;
      font-weight: 600;
      color: var(--text-primary);
      margin-bottom: 10px;
    }
    .popover-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 6px 0;
      font-size: 13px;
      border-top: 1px solid var(--border);
      gap: 8px;
    }
    .popover-key { color: var(--text-secondary); }
    .popover-val {
      color: var(--text-primary);
      font-family: var(--font-mono);
      font-size: 12px;
      text-align: right;
    }

    /* 3-Column Floating App Shell */
    .app-shell {
      flex: 1;
      min-height: 0;
      display: grid;
      grid-template-columns: calc(var(--sidebar-w) + 12px) minmax(0, 1fr) calc(var(--inspector-w) + 12px);
      position: relative;
      transition: grid-template-columns 200ms var(--ease-out);
    }
    .app-shell.sidebar-collapsed {
      grid-template-columns: 0px minmax(0, 1fr) calc(var(--inspector-w) + 12px);
    }
    .app-shell.inspector-collapsed {
      grid-template-columns: calc(var(--sidebar-w) + 12px) minmax(0, 1fr) 0px;
    }
    .app-shell.sidebar-collapsed.inspector-collapsed {
      grid-template-columns: 0px minmax(0, 1fr) 0px;
    }

    /* Left Sidebar (Floating 260px) */
    .sidebar {
      width: var(--sidebar-w);
      margin-right: 12px;
      background: var(--surface);
      backdrop-filter: blur(10px);
      border: 1px solid var(--border);
      border-radius: 14px;
      box-shadow: var(--float-shadow);
      display: flex;
      flex-direction: column;
      min-height: 0;
      overflow: hidden;
      transition: transform 200ms var(--ease-out), opacity 180ms var(--ease-out);
    }
    .app-shell.sidebar-collapsed .sidebar {
      border-color: transparent;
      box-shadow: none;
      opacity: 0;
      pointer-events: none;
    }
    .sidebar-top {
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      border-bottom: 1px solid var(--border);
    }
    .new-run-btn {
      min-height: 36px;
      width: 100%;
      padding: 0 12px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: var(--surface-raised);
      border: 1px solid var(--border-strong);
      border-radius: 6px;
      font-size: 13px;
      font-weight: 500;
      color: var(--text-primary);
      cursor: pointer;
      touch-action: manipulation;
      transition: background-color 160ms var(--ease-out), border-color 160ms var(--ease-out);
    }
    .new-run-btn:hover { background: var(--surface-hover); }

    .search-wrap {
      position: relative;
      display: flex;
      align-items: center;
    }
    .search-icon {
      position: absolute;
      left: 10px;
      color: var(--text-muted);
      pointer-events: none;
      display: inline-flex;
    }
    .search-input {
      width: 100%;
      min-height: 36px;
      padding: 0 46px 0 32px;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 6px;
      font-size: 13px;
      color: var(--text-primary);
      transition: border-color 160ms var(--ease-out);
    }
    .search-input::placeholder { color: var(--text-muted); }
    .search-input:focus { outline: none; border-color: var(--accent); }
    .kbd-hint {
      position: absolute;
      right: 8px;
      font-size: 12px;
      color: var(--text-muted);
      pointer-events: none;
    }

    .sidebar-section-label {
      padding: 12px 12px 6px;
      font-size: 12px;
      font-weight: 500;
      color: var(--text-secondary);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .runs-list {
      flex: 1;
      overflow-y: auto;
      padding: 0 8px 8px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .run-item {
      width: 100%;
      min-height: 44px;
      padding: 8px 10px;
      background: transparent;
      border: 1px solid transparent;
      border-radius: 6px;
      display: flex;
      flex-direction: column;
      gap: 2px;
      text-align: left;
      cursor: pointer;
      touch-action: manipulation;
      transition: background-color 150ms var(--ease-out), border-color 150ms var(--ease-out);
    }
    .run-item:hover { background: var(--surface-raised); }
    .run-item.active {
      background: var(--surface-raised);
      border-color: var(--accent-border);
    }
    .run-item-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      width: 100%;
    }
    .run-item-id {
      font-family: var(--font-mono);
      font-size: 12px;
      color: var(--text-primary);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      min-width: 0;
    }
    .run-item-status {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 12px;
      font-weight: 500;
      color: var(--text-secondary);
      flex-shrink: 0;
    }
    .run-item-status.pass { color: var(--pass); }
    .run-item-status.fail { color: var(--fail); }
    .run-item-status.running { color: var(--accent-ink); }
    .run-item-time {
      font-size: 12px;
      color: var(--text-muted);
      font-variant-numeric: tabular-nums;
    }

    .sidebar-footer {
      padding: 8px 12px;
      border-top: 1px solid var(--border);
      position: relative;
    }
    .settings-btn {
      width: 100%;
      min-height: 36px;
      padding: 0 10px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: transparent;
      border: 1px solid transparent;
      border-radius: 6px;
      font-size: 13px;
      color: var(--text-secondary);
      cursor: pointer;
      text-align: left;
      transition: background-color 150ms var(--ease-out), color 150ms var(--ease-out);
    }
    .settings-btn:hover {
      background: var(--surface-raised);
      color: var(--text-primary);
    }
    .settings-popover {
      position: fixed;
      top: auto;
      bottom: 72px;
      left: 20px;
      right: auto;
      width: 256px;
      z-index: 200;
      transform-origin: bottom left;
    }

    /* Center Chat Column (Transparent over animated grid so widgets float!) */
    .center-col {
      display: flex;
      flex-direction: column;
      min-width: 0;
      min-height: 0;
      background: transparent;
      position: relative;
      z-index: 1;
    }
    .thread-scroll {
      flex: 1;
      overflow-y: auto;
      padding: 24px 20px 20px;
      min-height: 0;
    }
    .thread-inner {
      max-width: 820px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    /* Empty State & 7-Category Drill-Down Explorer */
    .empty-state {
      max-width: 760px;
      margin: 18px auto 12px;
      text-align: center;
      animation: fade-in 200ms var(--ease-out);
    }
    .empty-heading {
      font-size: 26px;
      font-weight: 600;
      letter-spacing: -0.02em;
      color: var(--text-primary);
      text-wrap: balance;
      margin-bottom: 8px;
    }
    .empty-sub {
      font-size: 14px;
      color: var(--text-secondary);
      max-width: 580px;
      margin: 0 auto 24px;
      line-height: 1.6;
    }

    .explorer-view {
      transition: opacity 220ms var(--ease-out), transform 220ms var(--ease-out);
    }
    .explorer-view[hidden] { display: none !important; }
    .explorer-view.is-leaving {
      opacity: 0;
      transform: translateY(8px) scale(0.985);
      pointer-events: none;
    }
    .explorer-view.is-entering {
      animation: view-slide-up 260ms var(--ease-out) both;
    }
    @keyframes view-slide-up {
      from { opacity: 0; transform: translateY(10px) scale(0.99); }
      to { opacity: 1; transform: translateY(0) scale(1); }
    }

    .category-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
      text-align: left;
    }
    @media (max-width: 900px) {
      .category-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 560px) {
      .category-grid { grid-template-columns: minmax(0, 1fr); }
    }

    .category-card {
      min-height: 148px;
      padding: 15px 16px;
      background: var(--surface);
      backdrop-filter: blur(8px);
      border: 1px solid var(--border);
      border-radius: 14px;
      box-shadow: var(--float-shadow-sm);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 10px;
      cursor: pointer;
      text-align: left;
      touch-action: manipulation;
      transition: background-color 180ms var(--ease-out), border-color 180ms var(--ease-out), transform 180ms var(--ease-out), box-shadow 180ms var(--ease-out);
    }
    .category-card:hover {
      background: var(--claude-blush);
      border-color: var(--accent-border);
      box-shadow: var(--float-shadow);
      transform: translateY(-2px);
    }
    .category-card-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .category-icon-wrap {
      display: inline-flex;
      align-items: center;
      gap: 8px;
    }
    .category-icon-box {
      width: 30px;
      height: 30px;
      border-radius: 8px;
      background: var(--claude-blush);
      border: 1px solid rgba(255, 128, 0, 0.25);
      color: var(--claude-orange-ink);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .category-index {
      font-family: var(--font-mono);
      font-size: 12px;
      font-weight: 600;
      color: var(--text-secondary);
      font-variant-numeric: tabular-nums;
    }
    .category-count-pill {
      font-size: 12px;
      font-weight: 600;
      padding: 2px 9px;
      border-radius: 999px;
      background: var(--surface-raised);
      border: 1px solid var(--border);
      color: var(--claude-brown);
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
    }
    .category-card-title {
      font-size: 14px;
      font-weight: 600;
      color: var(--text-primary);
      line-height: 1.35;
    }
    .category-card-desc {
      font-size: 13px;
      color: var(--text-secondary);
      line-height: 1.45;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }
    .category-card-foot {
      display: flex;
      align-items: center;
      justify-content: flex-end;
      font-size: 12px;
      font-weight: 600;
      color: var(--claude-orange-ink);
      gap: 4px;
    }
    .category-arrow {
      transition: transform 160ms var(--ease-out);
      display: inline-block;
    }
    .category-card:hover .category-arrow {
      transform: translateX(3px);
    }

    /* Category Sub-View & Staggered Module Cards */
    .subview-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      padding: 10px 14px;
      margin-bottom: 14px;
      background: var(--surface);
      backdrop-filter: blur(8px);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--float-shadow-sm);
      text-align: left;
    }
    .subview-title-group {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
      min-width: 0;
    }
    .back-categories-btn {
      min-height: 36px;
      padding: 0 12px;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: var(--surface-raised);
      border: 1px solid var(--border-strong);
      border-radius: 8px;
      font-size: 13px;
      font-weight: 600;
      color: var(--text-primary);
      cursor: pointer;
      touch-action: manipulation;
      transition: background-color 160ms var(--ease-out), border-color 160ms var(--ease-out), transform 160ms var(--ease-out);
    }
    .back-categories-btn:hover {
      background: var(--claude-blush);
      border-color: var(--accent-border);
      transform: translateX(-2px);
    }
    .subview-title {
      font-size: 15px;
      font-weight: 600;
      color: var(--text-primary);
    }
    .modules-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
      text-align: left;
    }
    @media (max-width: 640px) {
      .modules-grid { grid-template-columns: minmax(0, 1fr); }
    }
    .module-card {
      min-height: 112px;
      padding: 13px 15px;
      background: var(--surface);
      backdrop-filter: blur(8px);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--float-shadow-sm);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 8px;
      cursor: pointer;
      text-align: left;
      touch-action: manipulation;
      animation: module-stagger-in 240ms var(--ease-out) backwards;
      animation-delay: calc(var(--stagger-i, 0) * 30ms);
      transition: background-color 160ms var(--ease-out), border-color 160ms var(--ease-out), transform 160ms var(--ease-out), box-shadow 160ms var(--ease-out);
    }
    @keyframes module-stagger-in {
      from { opacity: 0; transform: translateY(8px); }
      to { opacity: 1; transform: translateY(0); }
    }
    .module-card:hover {
      background: var(--claude-blush);
      border-color: var(--accent-border);
      box-shadow: var(--float-shadow);
      transform: translateY(-2px);
    }
    .module-card.active {
      background: var(--claude-blush);
      border-color: var(--claude-orange);
      box-shadow: 0 8px 22px -6px rgba(255, 128, 0, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.92);
    }
    .module-card-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .module-id-pill {
      font-family: var(--font-mono);
      font-size: 12px;
      font-weight: 600;
      color: var(--claude-orange-ink);
      background: rgba(255, 128, 0, 0.12);
      border: 1px solid rgba(255, 128, 0, 0.28);
      padding: 1px 7px;
      border-radius: 6px;
    }
    .module-num {
      font-family: var(--font-mono);
      font-size: 12px;
      color: var(--text-secondary);
      font-variant-numeric: tabular-nums;
    }
    .module-title {
      font-size: 14px;
      font-weight: 600;
      color: var(--text-primary);
      line-height: 1.35;
    }
    .module-desc {
      font-size: 13px;
      color: var(--text-secondary);
      line-height: 1.45;
    }
    .module-tags {
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
    }
    .module-tag {
      font-size: 12px;
      padding: 1px 7px;
      border-radius: 999px;
      background: var(--surface-raised);
      border: 1px solid var(--border);
      color: var(--text-secondary);
    }

    /* User Prompt Bubble (Right-aligned Claude style) */
    .user-msg-row {
      display: flex;
      justify-content: flex-end;
      width: 100%;
      animation: fade-in 180ms var(--ease-out);
    }
    .user-bubble {
      max-width: 72%;
      margin-left: auto;
      background: var(--claude-blush);
      border: 1px solid var(--accent-border);
      border-radius: 14px 14px 4px 14px;
      box-shadow: var(--float-shadow-sm);
      padding: 12px 16px;
      font-size: 14px;
      line-height: 1.55;
      color: var(--text-primary);
    }
    #bubble-spec-text {
      white-space: pre-wrap;
      word-break: break-word;
    }
    .chat-guide-body {
      padding: 18px 20px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      font-size: 14px;
      line-height: 1.6;
      color: var(--text-primary);
    }
    .chat-guide-body[hidden] { display: none; }
    .chat-guide-lead {
      font-size: 14px;
      color: var(--text-primary);
    }
    .chat-guide-box {
      background: var(--claude-paper);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    .chat-guide-box-title {
      font-size: 13px;
      font-weight: 600;
      color: var(--claude-brown);
    }
    .chat-guide-list {
      padding-left: 18px;
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-size: 13px;
      color: var(--text-secondary);
    }
    .chat-guide-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .user-bubble-label {
      font-size: 12px;
      font-weight: 600;
      color: var(--claude-brown);
      margin-bottom: 4px;
    }

    /* Assistant Response Row (Left-aligned Claude style with spinning asterisk DP) */
    .assistant-msg-row {
      display: flex;
      align-items: flex-start;
      gap: 12px;
      width: 100%;
      max-width: 94%;
      margin-right: auto;
      margin-top: 14px;
      animation: fade-in 200ms var(--ease-out);
    }
    .assistant-avatar {
      width: 36px;
      height: 36px;
      border-radius: 10px;
      background: var(--claude-orange);
      border: 1px solid rgba(107, 79, 59, 0.22);
      box-shadow: 0 4px 12px -2px rgba(255, 128, 0, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.35);
      overflow: hidden;
      flex-shrink: 0;
      display: flex;
      align-items: center;
      justify-content: center;
      margin-top: 4px;
      transition: transform 220ms var(--ease-out), box-shadow 220ms var(--ease-out);
    }
    .assistant-avatar-scale {
      width: 100%;
      height: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
      transform: scale(5.2);
      transform-origin: center center;
    }
    .assistant-avatar img {
      width: 36px;
      height: 36px;
      display: block;
      transform-origin: center center;
      will-change: transform;
    }
    .assistant-avatar.is-spinning {
      box-shadow: 0 6px 18px -2px rgba(255, 128, 0, 0.5), inset 0 1px 0 rgba(255, 255, 255, 0.45);
    }
    .assistant-avatar.is-spinning img {
      animation: rtl-asterisk-spin 4.2s linear infinite;
    }
    @keyframes rtl-asterisk-spin {
      from { transform: rotate(0deg); }
      to { transform: rotate(360deg); }
    }
    @media (max-width: 640px) {
      .user-bubble { max-width: 88%; }
      .assistant-msg-row { max-width: 100%; gap: 8px; }
    }

    /* Workbench Reply Run Card */
    .run-card {
      flex: 1;
      min-width: 0;
      background: var(--surface);
      backdrop-filter: blur(10px);
      border: 1px solid var(--border);
      border-radius: 14px;
      box-shadow: var(--float-shadow);
      overflow: hidden;
      animation: fade-in 200ms var(--ease-out);
    }
    @keyframes fade-in {
      from { opacity: 0; transform: translateY(4px); }
      to { opacity: 1; transform: translateY(0); }
    }
    .run-card-progress {
      height: 3px;
      width: 100%;
      background: var(--surface-raised);
      overflow: hidden;
    }
    .run-card-progress-fill {
      height: 100%;
      width: 0%;
      background: var(--accent);
      transition: width 240ms var(--ease-out), background-color 200ms var(--ease-out);
    }
    .run-card-progress-fill.pass { background: var(--pass); }
    .run-card-progress-fill.fail { background: var(--fail); }

    .run-card-header {
      padding: 14px 16px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
      border-bottom: 1px solid var(--border);
    }
    .run-card-title-group {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
      min-width: 0;
    }
    .run-card-id {
      font-family: var(--font-mono);
      font-size: 13px;
      font-weight: 500;
      color: var(--text-primary);
    }
    .status-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 500;
      border: 1px solid var(--border);
      background: var(--surface-raised);
      color: var(--text-secondary);
    }
    .status-pill.pass {
      color: var(--pass);
      background: var(--pass-bg);
      border-color: var(--pass-border);
    }
    .status-pill.fail {
      color: var(--fail);
      background: var(--fail-bg);
      border-color: var(--fail-border);
    }
    .status-pill.running {
      color: var(--accent-ink);
      background: var(--accent-bg);
      border-color: var(--accent-border);
    }
    .status-pill.repair {
      color: var(--repair);
      background: var(--repair-bg);
      border-color: var(--repair-border);
    }
    .run-elapsed {
      font-size: 13px;
      color: var(--text-secondary);
      font-variant-numeric: tabular-nums;
    }

    .run-card-actions {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .btn-secondary {
      min-height: 36px;
      padding: 0 12px;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: var(--surface-raised);
      border: 1px solid var(--border-strong);
      border-radius: 6px;
      font-size: 13px;
      font-weight: 500;
      color: var(--text-primary);
      cursor: pointer;
      touch-action: manipulation;
      transition: background-color 160ms var(--ease-out), border-color 160ms var(--ease-out);
    }
    .btn-secondary:hover:not(:disabled) { background: var(--surface-hover); }
    .btn-secondary:disabled { opacity: 0.45; cursor: not-allowed; }

    /* Collapsible Agent Steps Log in Run Card */
    .steps-accordion {
      border-bottom: 1px solid var(--border);
    }
    .steps-toggle {
      width: 100%;
      min-height: 40px;
      padding: 8px 16px;
      background: transparent;
      border: none;
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 13px;
      color: var(--text-secondary);
      cursor: pointer;
      text-align: left;
      transition: background-color 150ms var(--ease-out), color 150ms var(--ease-out);
    }
    .steps-toggle:hover {
      background: var(--surface-raised);
      color: var(--text-primary);
    }
    .steps-toggle-left {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      min-width: 0;
    }
    .steps-chevron {
      transition: transform 180ms var(--ease-out);
      display: inline-flex;
    }
    .steps-toggle[aria-expanded="true"] .steps-chevron {
      transform: rotate(90deg);
    }
    .steps-body {
      padding: 0 16px 12px;
      max-height: 220px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .steps-body[hidden] { display: none; }
    .step-log-row {
      display: flex;
      gap: 10px;
      font-size: 13px;
      line-height: 1.5;
      padding: 4px 8px;
      border-radius: 4px;
    }
    .step-log-row.highlight {
      background: var(--accent-bg);
    }
    .step-log-time {
      font-family: var(--font-mono);
      font-size: 12px;
      color: var(--text-muted);
      font-variant-numeric: tabular-nums;
      flex-shrink: 0;
    }
    .step-log-agent {
      font-weight: 500;
      color: var(--accent-ink);
      flex-shrink: 0;
    }
    .step-log-msg {
      color: var(--text-primary);
      word-break: break-word;
    }

    /* Results Tabs inside Run Card */
    .tabs-bar {
      display: flex;
      gap: 4px;
      padding: 0 16px;
      border-bottom: 1px solid var(--border);
      background: var(--surface-raised);
      overflow-x: auto;
    }
    .tab-btn {
      min-height: 42px;
      padding: 0 12px;
      background: transparent;
      border: none;
      border-bottom: 2px solid transparent;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 14px;
      font-weight: 500;
      color: var(--text-secondary);
      cursor: pointer;
      white-space: nowrap;
      transition: color 160ms var(--ease-out), border-color 160ms var(--ease-out);
    }
    .tab-btn:hover { color: var(--text-primary); }
    .tab-btn[aria-selected="true"] {
      color: var(--text-primary);
      border-bottom-color: var(--accent);
    }
    .tab-badge {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      font-size: 12px;
      padding: 1px 6px;
      border-radius: 999px;
      font-variant-numeric: tabular-nums;
    }
    .tab-badge.error {
      background: var(--fail-bg);
      color: var(--fail);
      border: 1px solid var(--fail-border);
    }
    .tab-badge.warn {
      background: var(--repair-bg);
      color: var(--repair);
      border: 1px solid var(--repair-border);
    }

    .tab-panel {
      display: none;
      padding: 16px;
      animation: panel-in 180ms var(--ease-out);
    }
    .tab-panel.active { display: block; }
    @keyframes panel-in {
      from { opacity: 0; transform: translateY(2px); }
      to { opacity: 1; transform: translateY(0); }
    }

    /* Code Viewer (RTL & Testbench) */
    .code-shell {
      border: 1px solid var(--border);
      border-radius: 10px;
      background: var(--claude-surface);
      overflow: hidden;
    }
    .code-toolbar {
      position: sticky;
      top: 0;
      z-index: 3;
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 6px 10px;
      background: var(--surface-raised);
      border-bottom: 1px solid var(--border);
    }
    .code-filename {
      font-family: var(--font-mono);
      font-size: 12px;
      color: var(--text-secondary);
    }
    .code-toolbar-actions {
      display: flex;
      gap: 6px;
    }
    .toolbar-btn {
      min-height: 36px;
      padding: 0 10px;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: var(--surface);
      border: 1px solid var(--border-strong);
      border-radius: 6px;
      font-size: 12px;
      font-weight: 500;
      color: var(--text-primary);
      cursor: pointer;
      transition: background-color 150ms var(--ease-out);
    }
    .toolbar-btn:hover { background: var(--surface-hover); }

    .code-scroll {
      overflow-x: auto;
      max-height: 440px;
      overflow-y: auto;
    }
    .code-table {
      width: 100%;
      border-collapse: collapse;
      font-family: var(--font-mono);
      font-size: 13px;
      line-height: 1.55;
    }
    .code-ln {
      width: 1%;
      min-width: 42px;
      padding: 0 12px;
      text-align: right;
      color: var(--text-muted);
      user-select: none;
      font-variant-numeric: tabular-nums;
      border-right: 1px solid var(--border);
      vertical-align: top;
    }
    .code-line {
      padding: 0 14px;
      white-space: pre;
      color: var(--text-primary);
    }
    .tok-kw { color: #B85200; font-weight: 500; }
    .tok-dir { color: #6B4F3B; font-weight: 500; }
    .tok-num { color: #9A5B13; }
    .tok-str { color: #15803D; }
    .tok-cmt { color: #7A6A5B; font-style: italic; }

    /* EDA Log Lines */
    .eda-scroll {
      overflow-x: auto;
      max-height: 440px;
      overflow-y: auto;
      padding: 12px 14px;
      font-family: var(--font-mono);
      font-size: 13px;
      line-height: 1.55;
    }
    .eda-line {
      white-space: pre;
      padding: 1px 6px;
      border-radius: 3px;
    }
    .eda-line.err {
      background: var(--fail-bg);
      color: var(--fail);
    }
    .eda-line.warn {
      background: var(--repair-bg);
      color: var(--repair);
    }
    .eda-tag {
      display: inline-block;
      font-size: 12px;
      font-weight: 600;
      margin-right: 8px;
    }

    /* Structured Prose & Tables (Arch, Reqs, Review) */
    .doc-stack {
      display: flex;
      flex-direction: column;
      gap: 16px;
    }
    .doc-toolbar {
      display: flex;
      justify-content: flex-end;
    }
    .doc-heading {
      font-size: 15px;
      font-weight: 600;
      color: var(--text-primary);
      margin-bottom: 6px;
    }
    .doc-subheading {
      font-size: 13px;
      font-weight: 600;
      color: var(--text-secondary);
      margin-bottom: 8px;
    }
    .doc-prose {
      font-size: 14px;
      line-height: 1.6;
      color: var(--text-secondary);
    }
    .kv-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
      gap: 10px;
    }
    .kv-item {
      padding: 10px 12px;
      background: var(--surface-raised);
      border: 1px solid var(--border);
      border-radius: 6px;
    }
    .kv-label { font-size: 12px; color: var(--text-secondary); }
    .kv-val { font-size: 14px; font-weight: 500; color: var(--text-primary); margin-top: 2px; }

    .data-table-wrap {
      overflow-x: auto;
      border: 1px solid var(--border);
      border-radius: 8px;
    }
    .data-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
      text-align: left;
    }
    .data-table th {
      background: var(--surface-raised);
      color: var(--text-secondary);
      font-weight: 500;
      padding: 8px 12px;
      border-bottom: 1px solid var(--border);
    }
    .data-table td {
      padding: 8px 12px;
      border-bottom: 1px solid var(--border);
      color: var(--text-primary);
      vertical-align: top;
    }
    .data-table tr:last-child td { border-bottom: none; }
    .mono-cell { font-family: var(--font-mono); font-size: 12px; }

    .doc-list {
      padding-left: 18px;
      display: flex;
      flex-direction: column;
      gap: 4px;
      color: var(--text-secondary);
      font-size: 14px;
    }

    .verdict-banner {
      padding: 14px 16px;
      border-radius: 8px;
      border: 1px solid var(--border);
      display: flex;
      align-items: flex-start;
      gap: 12px;
    }
    .verdict-banner.pass {
      background: var(--pass-bg);
      border-color: var(--pass-border);
      color: var(--pass);
    }
    .verdict-banner.fail {
      background: var(--fail-bg);
      border-color: var(--fail-border);
      color: var(--fail);
    }
    .verdict-title { font-size: 15px; font-weight: 600; }
    .verdict-sub { font-size: 14px; color: var(--text-primary); margin-top: 2px; }

    /* Skeleton & Panel Empty States */
    .skeleton {
      height: 16px;
      border-radius: 4px;
      background: linear-gradient(90deg, var(--surface-raised) 25%, var(--surface-hover) 50%, var(--surface-raised) 75%);
      background-size: 200% 100%;
      animation: shimmer 1.4s infinite;
    }
    @keyframes shimmer {
      0% { background-position: 200% 0; }
      100% { background-position: -200% 0; }
    }
    .panel-empty {
      padding: 24px 16px;
      text-align: center;
      font-size: 13px;
      color: var(--text-secondary);
      border: 1px dashed var(--border);
      border-radius: 8px;
    }

    /* Fixed Floating Bottom Composer */
    .composer-dock {
      padding: 6px 12px 4px;
      background: transparent;
      border-top: none;
    }
    .composer-inner {
      max-width: 760px;
      margin: 0 auto;
    }
    .composer-error {
      margin-bottom: 10px;
      padding: 10px 12px;
      border-radius: 10px;
      background: var(--fail-bg);
      border: 1px solid var(--fail-border);
      box-shadow: var(--float-shadow-sm);
      color: var(--text-primary);
      font-size: 13px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }
    .composer-error[hidden] { display: none; }

    /* Interactive Editable Parameter & Requirements Widget */
    .param-widget {
      margin-bottom: 10px;
      background: var(--surface);
      backdrop-filter: blur(10px);
      border: 1px solid var(--accent-border);
      border-radius: 14px;
      box-shadow: var(--float-shadow);
      padding: 12px 14px;
      animation: widget-slide-in 200ms var(--ease-out);
    }
    .param-widget[hidden] { display: none; }
    @keyframes widget-slide-in {
      from { opacity: 0; transform: translateY(8px); }
      to { opacity: 1; transform: translateY(0); }
    }
    .param-widget-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      padding-bottom: 10px;
      margin-bottom: 10px;
      border-bottom: 1px solid var(--border);
    }
    .param-widget-title-wrap {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      min-width: 0;
    }
    .param-widget-title {
      font-size: 14px;
      font-weight: 600;
      color: var(--text-primary);
    }
    .param-widget-actions {
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .param-action-btn {
      min-height: 36px;
      padding: 0 10px;
      background: var(--surface-raised);
      border: 1px solid var(--border);
      border-radius: 8px;
      font-size: 12px;
      font-weight: 600;
      color: var(--text-primary);
      cursor: pointer;
      touch-action: manipulation;
      transition: background-color 150ms var(--ease-out), border-color 150ms var(--ease-out);
    }
    .param-action-btn:hover {
      background: var(--claude-blush);
      border-color: var(--accent-border);
    }
    .param-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
      gap: 10px;
      margin-bottom: 10px;
    }
    .param-field {
      display: flex;
      flex-direction: column;
      gap: 4px;
      min-width: 0;
    }
    .param-label {
      font-size: 12px;
      font-weight: 500;
      color: var(--text-secondary);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .param-input,
    .param-select {
      min-height: 36px;
      width: 100%;
      padding: 0 10px;
      background: var(--claude-paper);
      border: 1px solid var(--border-strong);
      border-radius: 8px;
      font-size: 13px;
      color: var(--text-primary);
    }
    .param-input:focus,
    .param-select:focus {
      outline: none;
      border-color: var(--claude-orange);
    }
    .param-extra-row {
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .composer-box {
      background: var(--surface);
      backdrop-filter: blur(10px);
      border: 1px solid var(--border-strong);
      border-radius: 14px;
      box-shadow: var(--float-shadow);
      padding: 10px 14px;
      transition: padding 220ms var(--ease-out), border-color 160ms var(--ease-out), box-shadow 160ms var(--ease-out);
    }
    .composer-box.is-compact {
      padding: 8px 12px;
      box-shadow: var(--float-shadow-sm);
    }
    .composer-box:focus-within {
      border-color: var(--claude-orange);
      box-shadow: var(--float-shadow-hover);
    }
    .composer-textarea {
      width: 100%;
      background: transparent;
      border: none;
      resize: none;
      font-size: 14px;
      line-height: 1.55;
      color: var(--text-primary);
      height: 46px;
      min-height: 46px;
      max-height: 196px;
      overflow-y: auto;
      transition: height 220ms var(--ease-out), min-height 220ms var(--ease-out);
    }
    .composer-box.is-compact .composer-textarea {
      height: 36px;
      min-height: 36px;
    }
    .composer-textarea::placeholder { color: var(--text-muted); }
    .composer-textarea:focus { outline: none; }
    .composer-bar {
      margin-top: 8px;
      padding-top: 8px;
      border-top: 1px solid var(--border);
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }
    .profile-select {
      min-height: 36px;
      padding: 0 10px;
      background-color: var(--surface-raised);
      color: var(--text-primary);
      border: 1px solid var(--border);
      border-radius: 6px;
      font-size: 13px;
      cursor: pointer;
    }
    .send-btn {
      min-height: 36px;
      padding: 0 16px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: var(--btn-primary-bg);
      color: var(--btn-primary-fg);
      border: 1px solid rgba(107, 79, 59, 0.18);
      border-radius: 8px;
      box-shadow: 0 4px 12px -2px rgba(255, 128, 0, 0.38), inset 0 1px 0 rgba(255, 255, 255, 0.35);
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      touch-action: manipulation;
      transition: background-color 160ms var(--ease-out), transform 160ms var(--ease-out), opacity 160ms var(--ease-out);
    }
    .send-btn:hover:not(:disabled) {
      background: var(--claude-orange-hover);
      transform: translateY(-1px);
    }
    .send-btn:disabled { opacity: 0.45; cursor: not-allowed; }

    /* Right Rail: Separate Floating Run Inspector & Files Widgets (320px) */
    .inspector-rail {
      width: var(--inspector-w);
      margin-left: 12px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      min-height: 0;
      transition: transform 200ms var(--ease-out), opacity 180ms var(--ease-out);
    }
    .app-shell.inspector-collapsed .inspector-rail {
      opacity: 0;
      pointer-events: none;
    }
    .inspector-card,
    .files-card {
      background: var(--surface);
      backdrop-filter: blur(10px);
      border: 1px solid var(--border);
      border-radius: 14px;
      box-shadow: var(--float-shadow);
      display: flex;
      flex-direction: column;
      min-height: 0;
      overflow: hidden;
    }
    .inspector-card {
      flex: 1 1 auto;
    }
    .files-card {
      flex: 0 0 auto;
      max-height: 248px;
    }
    .inspector-head {
      padding: 10px 14px;
      border-bottom: 1px solid var(--border);
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-shrink: 0;
    }
    .inspector-title {
      font-size: 13px;
      font-weight: 600;
      color: var(--text-primary);
    }
    .files-count-pill {
      font-family: var(--font-mono);
      font-size: 12px;
      color: var(--text-secondary);
      font-variant-numeric: tabular-nums;
    }
    .inspector-scroll {
      flex: 1;
      overflow-y: auto;
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .files-scroll {
      flex: 1;
      overflow-y: auto;
      padding: 8px 12px;
    }
    .repair-banner {
      padding: 8px 12px;
      border-radius: 8px;
      background: var(--repair-bg);
      border: 1px solid var(--repair-border);
      color: var(--repair);
      font-size: 12px;
      font-weight: 500;
    }
    .repair-banner[hidden] { display: none; }

    /* Vertical 8-Agent Stepper (Clean, quiet hairline rows) */
    .stepper {
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .step-btn {
      width: 100%;
      padding: 9px 10px;
      background: var(--claude-paper);
      border: 1px solid var(--border);
      border-radius: 8px;
      display: flex;
      flex-direction: column;
      gap: 3px;
      text-align: left;
      cursor: pointer;
      touch-action: manipulation;
      transition: background-color 160ms var(--ease-out), border-color 160ms var(--ease-out);
    }
    .step-btn:hover {
      background: var(--claude-blush);
      border-color: var(--border-strong);
    }
    .step-btn.running {
      background: var(--claude-blush);
      border-color: var(--claude-orange);
    }
    .step-btn.done {
      background: var(--claude-paper);
      border-color: var(--border);
    }
    .step-btn.failed {
      background: #FEF6F6;
      border-color: var(--fail-border);
    }
    .step-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
    }
    .step-name {
      font-size: 13px;
      font-weight: 600;
      color: var(--text-primary);
    }
    .step-right-meta {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }
    .step-dur {
      font-family: var(--font-mono);
      font-size: 12px;
      color: var(--text-secondary);
      font-variant-numeric: tabular-nums;
    }
    .step-status {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 12px;
      font-weight: 500;
      color: var(--text-secondary);
      flex-shrink: 0;
    }
    .step-status.running { color: var(--accent-ink); }
    .step-status.done { color: var(--pass); }
    .step-status.failed { color: var(--fail); }
    .step-status.skipped { color: var(--text-muted); }

    .step-role {
      font-size: 12px;
      color: var(--text-secondary);
      line-height: 1.4;
    }

    /* Summary Block */
    .inspector-block {
      border-top: 1px solid var(--border);
      padding-top: 12px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .block-title {
      font-size: 12px;
      font-weight: 600;
      color: var(--text-secondary);
    }
    .summary-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 13px;
      color: var(--text-secondary);
    }
    .summary-val {
      font-weight: 600;
      color: var(--text-primary);
      font-variant-numeric: tabular-nums;
    }
    .checks-list {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 2px;
    }
    .check-badge {
      font-size: 12px;
      padding: 2px 8px;
      border-radius: 6px;
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text-secondary);
    }
    .check-badge.pass { color: var(--pass); border-color: var(--pass-border); background: var(--pass-bg); }
    .check-badge.fail { color: var(--fail); border-color: var(--fail-border); background: var(--fail-bg); }

    .file-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      padding: 4px 0;
      border-bottom: 1px solid var(--border);
    }
    .file-row:last-child { border-bottom: none; }
    .file-name {
      font-family: var(--font-mono);
      font-size: 12px;
      color: var(--text-primary);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      min-width: 0;
    }
    .file-actions {
      display: inline-flex;
      gap: 4px;
      flex-shrink: 0;
    }
    .mini-btn {
      min-height: 36px;
      padding: 0 8px;
      background: transparent;
      border: 1px solid var(--border);
      border-radius: 4px;
      font-size: 12px;
      color: var(--text-secondary);
      cursor: pointer;
    }
    .mini-btn:hover { background: var(--surface-raised); color: var(--text-primary); }

    .settings-actions {
      margin-top: 10px;
      padding-top: 10px;
      border-top: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    .settings-action-btn {
      width: 100%;
      min-height: 36px;
      padding: 0 10px;
      background: var(--claude-paper);
      border: 1px solid var(--border);
      border-radius: 8px;
      font-size: 13px;
      font-weight: 500;
      color: var(--text-primary);
      text-align: left;
      cursor: pointer;
      transition: background-color 150ms var(--ease-out), border-color 150ms var(--ease-out);
    }
    .settings-action-btn:hover {
      background: var(--claude-blush);
      border-color: var(--accent-border);
    }
    .settings-action-btn.danger {
      color: var(--fail);
      border-color: var(--fail-border);
      background: #FEF6F6;
    }
    .settings-action-btn.danger:hover {
      background: var(--fail-bg);
    }

    .format-select {
      min-height: 28px;
      padding: 0 6px;
      background: var(--claude-paper);
      border: 1px solid var(--border);
      border-radius: 4px;
      font-size: 12px;
      color: var(--text-primary);
      cursor: pointer;
    }

    /* Account Modal */
    .account-backdrop {
      position: fixed;
      inset: 0;
      z-index: 60;
      background: rgba(43, 33, 24, 0.28);
      backdrop-filter: blur(3px);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 16px;
    }
    .account-backdrop[hidden] { display: none; }
    .account-modal {
      width: 100%;
      max-width: 420px;
      background: var(--claude-paper);
      border: 1px solid var(--border-strong);
      border-radius: 14px;
      box-shadow: var(--float-shadow-hover);
      padding: 18px 20px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .account-modal-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid var(--border);
      padding-bottom: 10px;
    }
    .account-modal-title {
      font-size: 15px;
      font-weight: 600;
      color: var(--text-primary);
    }

    /* Responsive Floating Drawers */
    .drawer-backdrop {
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(43, 33, 24, 0.25);
      backdrop-filter: blur(2px);
      z-index: 35;
    }
    .drawer-backdrop.open { display: block; }

    @media (max-width: 1100px) {
      .app-shell,
      .app-shell.inspector-collapsed {
        grid-template-columns: calc(var(--sidebar-w) + 12px) minmax(0, 1fr);
      }
      .app-shell.sidebar-collapsed,
      .app-shell.sidebar-collapsed.inspector-collapsed {
        grid-template-columns: 0px minmax(0, 1fr);
      }
      .inspector-rail {
        position: fixed;
        top: 72px;
        right: 12px;
        bottom: 12px;
        margin-left: 0;
        width: var(--inspector-w);
        max-width: calc(100vw - 24px);
        z-index: 40;
        transform: translateX(0);
        opacity: 1 !important;
        pointer-events: auto !important;
      }
      .app-shell.inspector-collapsed .inspector-rail {
        transform: translateX(calc(100% + 24px));
        pointer-events: none !important;
      }
    }

    @media (max-width: 800px) {
      .app-shell,
      .app-shell.sidebar-collapsed,
      .app-shell.inspector-collapsed,
      .app-shell.sidebar-collapsed.inspector-collapsed {
        grid-template-columns: minmax(0, 1fr);
      }
      .kbd-hint { display: none; }
      .sidebar {
        position: fixed;
        top: calc(var(--topbar-h) + max(12px, env(safe-area-inset-top)) + 10px);
        left: max(10px, env(safe-area-inset-left));
        bottom: max(10px, env(safe-area-inset-bottom));
        margin-right: 0;
        width: min(300px, calc(100vw - 20px));
        max-width: calc(100vw - 20px);
        background: var(--claude-paper);
        z-index: 40;
        transform: translateX(0);
        opacity: 1 !important;
        pointer-events: auto !important;
        -webkit-overflow-scrolling: touch;
      }
      .inspector-rail {
        top: calc(var(--topbar-h) + max(12px, env(safe-area-inset-top)) + 10px);
        right: max(10px, env(safe-area-inset-right));
        bottom: max(10px, env(safe-area-inset-bottom));
        width: min(320px, calc(100vw - 20px));
        max-width: calc(100vw - 20px);
        -webkit-overflow-scrolling: touch;
      }
      .app-shell.sidebar-collapsed .sidebar {
        transform: translateX(calc(-100% - 24px));
        pointer-events: none !important;
      }
    }

    @media (max-width: 640px) {
      body {
        padding: max(8px, env(safe-area-inset-top)) max(8px, env(safe-area-inset-right)) max(8px, env(safe-area-inset-bottom)) max(8px, env(safe-area-inset-left));
        gap: 8px;
      }
      .topbar {
        padding: 0 8px;
        border-radius: 10px;
      }
      .topbar-left, .topbar-right { gap: 6px; }
      .icon-btn { width: 40px; min-height: 40px; }
      .brand { font-size: 14px; gap: 8px; padding: 0 2px; }
      .brand-logo-tile, .brand-logo-tile img { width: 30px; height: 30px; }
      .health-btn { min-height: 36px; padding: 0 9px; font-size: 12px; gap: 6px; }
      .powered-prefix { display: none; }
      .popover {
        width: min(290px, calc(100vw - 24px));
        max-width: calc(100vw - 24px);
      }
      .settings-popover {
        left: 12px;
        width: min(280px, calc(100vw - 24px));
        bottom: max(68px, calc(env(safe-area-inset-bottom) + 60px));
      }
      .thread-scroll {
        padding: 12px 6px 12px;
        -webkit-overflow-scrolling: touch;
      }
      .empty-state { margin: 8px auto 8px; }
      .empty-logo-tile { width: 54px; height: 54px; margin-bottom: 12px; }
      .empty-logo-tile img { width: 54px; height: 54px; }
      .empty-heading { font-size: 20px; }
      .empty-sub { font-size: 13px; margin-bottom: 16px; }
      .category-card { min-height: 110px; padding: 12px 14px; }
      .assistant-avatar { display: none; }
      .assistant-msg-row { max-width: 100%; }
      .user-bubble { max-width: 92%; font-size: 14px; }
      .run-card-header { padding: 12px; gap: 8px; }
      .run-card-actions { width: 100%; justify-content: flex-start; flex-wrap: wrap; }
      .tabs-bar {
        padding: 0 8px;
        -webkit-overflow-scrolling: touch;
        scrollbar-width: none;
      }
      .tabs-bar::-webkit-scrollbar { display: none; }
      .tab-btn { min-height: 44px; padding: 0 10px; font-size: 13px; }
      .tab-panel { padding: 10px; }
      .code-toolbar { flex-wrap: wrap; gap: 6px; padding: 8px; }
      .code-toolbar-actions { flex-wrap: wrap; gap: 5px; max-width: 100%; }
      .code-scroll { max-height: 52dvh; -webkit-overflow-scrolling: touch; }
      .code-table { font-size: 12px; }
      .code-ln { min-width: 34px; padding: 0 8px; }
      .code-line { padding: 0 10px; }
      .composer-dock { padding: 4px 2px 2px; }
      .composer-box, .composer-box.is-compact { padding: 8px 10px; border-radius: 12px; }
      .composer-textarea,
      .profile-select,
      .search-input,
      .param-input,
      .param-select,
      .account-modal input {
        font-size: 16px;
      }
      .composer-bar { gap: 8px; flex-wrap: nowrap; }
      .profile-select {
        flex: 1 1 0;
        min-width: 0;
        max-width: 100%;
        min-height: 44px;
        text-overflow: ellipsis;
      }
      .send-btn {
        flex-shrink: 0;
        min-height: 44px;
        padding: 0 14px;
        font-size: 14px;
      }
      .icon-btn,
      .toolbar-btn,
      .mini-btn,
      .param-action-btn,
      .btn-secondary {
        min-height: 42px;
      }
      .param-widget { max-height: 44dvh; overflow-y: auto; padding: 10px 12px; }
      .param-grid { grid-template-columns: minmax(0, 1fr); gap: 8px; }
      .account-modal { padding: 16px; max-height: 88dvh; overflow-y: auto; }
    }

    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        animation-duration: 0.01ms !important;
        animation-iteration-count: 1 !important;
        transition-duration: 0.01ms !important;
      }
    }
  </style>
</head>
<body>
  <div class="bg-grid-layer" aria-hidden="true"></div>
  <div class="bg-vignette" aria-hidden="true"></div>

  <!-- Slim 48px Top Bar -->
  <header class="topbar">
    <div class="topbar-left">
      <button type="button" class="icon-btn" id="toggle-sidebar-btn" aria-label="Toggle past executions sidebar" onclick="toggleSidebar()">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <rect x="3" y="3" width="18" height="18" rx="2"/><line x1="9" y1="3" x2="9" y2="21"/>
        </svg>
      </button>
      <div class="brand">
        <span class="brand-logo-tile">
          <img src="/logo.png" width="34" height="34" alt="RTL labs. logo" fetchpriority="high">
        </span>
        <span>RTL labs.</span>
      </div>
    </div>

    <div class="topbar-right">
      <button type="button" class="health-btn" id="health-btn" aria-expanded="false" aria-controls="health-popover" onclick="event.stopPropagation(); toggleMenuPopover('health-popover', 'health-btn')">
        <img class="powered-logo" src="/iit-dwd-logo.png" width="22" height="22" alt="IIT Dharwad logo">
        <span><span class="powered-prefix">Powered By </span>IIT DWD</span>
      </button>

      <div class="popover" id="health-popover" role="dialog" aria-label="Environment details" hidden>
        <div class="popover-title">Environment status</div>
        <div class="popover-row">
          <span class="popover-key">WSL2 EDA</span>
          <span class="popover-val" id="pop-wsl">Checking…</span>
        </div>
        <div class="popover-row">
          <span class="popover-key">Primary model</span>
          <span class="popover-val" id="pop-primary">qwen2.5-coder:3b</span>
        </div>
        <div class="popover-row">
          <span class="popover-key">Fast model</span>
          <span class="popover-val" id="pop-fast">qwen2.5-coder:1.5b</span>
        </div>
        <div class="popover-row">
          <span class="popover-key">Ollama daemon</span>
          <span class="popover-val" id="pop-ollama">Checking…</span>
        </div>
      </div>

      <button type="button" class="icon-btn" id="toggle-inspector-btn" aria-label="Toggle run inspector panel" onclick="toggleInspector()">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <rect x="3" y="3" width="18" height="18" rx="2"/><line x1="15" y1="3" x2="15" y2="21"/>
        </svg>
      </button>
    </div>
  </header>

  <div class="drawer-backdrop" id="drawer-backdrop" onclick="closeMobileDrawers()"></div>

  <!-- 3-Column App Shell -->
  <div class="app-shell" id="app-shell">

    <!-- Left Sidebar (260px) -->
    <aside class="sidebar" id="sidebar" aria-label="Run history">
      <div class="sidebar-top">
        <button type="button" class="new-run-btn" onclick="startNewRun()">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>
          </svg>
          <span>New run</span>
        </button>

        <div class="search-wrap">
          <span class="search-icon" aria-hidden="true">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>
            </svg>
          </span>
          <input type="search" class="search-input" id="runs-search" aria-label="Search past executions" placeholder="Search runs…" oninput="renderRunsList()" autocomplete="off" spellcheck="false">
          <span class="kbd-hint" id="search-kbd">Ctrl K</span>
        </div>
      </div>

      <div class="sidebar-section-label">
        <span>Past executions</span>
        <span id="runs-count" style="font-variant-numeric: tabular-nums;">0</span>
      </div>

      <div class="runs-list" id="runs-list" role="list">
        <div class="skeleton" style="margin: 6px 4px; height: 42px;"></div>
        <div class="skeleton" style="margin: 4px 4px; height: 42px;"></div>
        <div class="skeleton" style="margin: 4px 4px; height: 42px;"></div>
      </div>

      <div class="sidebar-footer">
        <button type="button" class="settings-btn" id="settings-btn" aria-expanded="false" aria-controls="settings-popover" onclick="event.stopPropagation(); toggleMenuPopover('settings-popover', 'settings-btn')">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>
          </svg>
          <span>Settings</span>
        </button>
      </div>
    </aside>

    <!-- Center Chat & Run Thread -->
    <main class="center-col" id="main-col">
      <div class="thread-scroll" id="thread-scroll">
        <div class="thread-inner" id="thread-inner">

          <!-- Empty State -->
          <div class="empty-state" id="empty-state">
            <div class="empty-logo-tile">
              <img src="/logo.png" width="68" height="68" alt="RTL labs." fetchpriority="high">
            </div>
            <h1 class="empty-heading">What hardware do you want to build?</h1>
            <p class="empty-sub">Choose one of 7 hardware domains below to explore 50 parameterized RTL modules, customize ports and reset styles live, or type your own specification.</p>

            <!-- 7 Category Flashcards (Default View) -->
            <div id="category-view" class="explorer-view">
              <div class="category-grid" id="category-grid" role="list" aria-label="RTL module categories"></div>
            </div>

            <!-- Category Sub-View (Hidden until a category is clicked) -->
            <div id="module-subview" class="explorer-view" hidden>
              <div class="subview-header">
                <button type="button" class="back-categories-btn" onclick="backToCategories()">
                  <span aria-hidden="true">←</span>
                  <span>Back to 7 Categories</span>
                </button>
                <div class="subview-title-group">
                  <h2 class="subview-title" id="subview-title">Category</h2>
                  <span class="category-count-pill" id="subview-count">0 Modules</span>
                </div>
              </div>
              <div class="modules-grid" id="modules-grid" role="list" aria-label="Category modules"></div>
            </div>
          </div>

          <!-- Active / Selected Run Thread -->
          <div id="run-thread" hidden>
            <div class="user-msg-row">
              <div class="user-bubble">
                <div class="user-bubble-label">Specification</div>
                <div id="bubble-spec-text"></div>
              </div>
            </div>

            <div class="assistant-msg-row">
              <div class="assistant-avatar" id="assistant-avatar" title="RTL Coder">
                <div class="assistant-avatar-scale">
                  <img src="/asterisk-mark.png" width="36" height="36" alt="RTL Coder">
                </div>
              </div>

              <article class="run-card" id="run-card" aria-live="polite">
              <div class="run-card-progress" aria-hidden="true">
                <div class="run-card-progress-fill" id="run-progress-fill"></div>
              </div>

              <div class="run-card-header">
                <div class="run-card-title-group">
                  <span class="run-card-id" id="card-run-id">—</span>
                  <span class="status-pill" id="card-status-pill">
                    <span class="dot" id="card-status-dot"></span>
                    <span id="card-status-text">Standby</span>
                  </span>
                  <span class="run-elapsed" id="card-elapsed">0s</span>
                </div>

                <div class="run-card-actions">
                  <button type="button" class="btn-secondary" id="wave-btn" onclick="openWaveforms()">
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                      <polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>
                    </svg>
                    <span>Open waveforms in GTKWave</span>
                  </button>
                </div>
              </div>

              <div class="chat-guide-body" id="chat-guide-body" hidden></div>

              <div id="run-pipeline-body">
              <!-- Collapsible Agent Activity Steps -->
              <div class="steps-accordion">
                <button type="button" class="steps-toggle" id="steps-toggle" aria-expanded="false" aria-controls="steps-body" onclick="toggleStepsAccordion()">
                  <span class="steps-toggle-left">
                    <span class="steps-chevron" aria-hidden="true">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><polyline points="9 18 15 12 9 6"/></svg>
                    </span>
                    <span id="steps-summary-label">Agent activity log</span>
                  </span>
                  <span id="steps-count-label" style="font-variant-numeric: tabular-nums;">0 events</span>
                </button>
                <div class="steps-body" id="steps-body" hidden></div>
              </div>

              <!-- 6 Result Tabs -->
              <div class="tabs-bar" role="tablist" aria-label="Run output artifacts" onkeydown="handleTabKeydown(event)">
                <button type="button" class="tab-btn" id="tabbtn-rtl" role="tab" aria-selected="true" aria-controls="panel-rtl" onclick="switchTab('rtl')">
                  <span>RTL</span>
                </button>
                <button type="button" class="tab-btn" id="tabbtn-testbench" role="tab" aria-selected="false" aria-controls="panel-testbench" onclick="switchTab('testbench')">
                  <span>Testbench</span>
                </button>
                <button type="button" class="tab-btn" id="tabbtn-eda" role="tab" aria-selected="false" aria-controls="panel-eda" onclick="switchTab('eda')">
                  <span>EDA logs</span>
                  <span class="tab-badge" id="badge-tab-eda" hidden></span>
                </button>
                <button type="button" class="tab-btn" id="tabbtn-architecture" role="tab" aria-selected="false" aria-controls="panel-architecture" onclick="switchTab('architecture')">
                  <span>Architecture</span>
                </button>
                <button type="button" class="tab-btn" id="tabbtn-requirements" role="tab" aria-selected="false" aria-controls="panel-requirements" onclick="switchTab('requirements')">
                  <span>Requirements</span>
                </button>
                <button type="button" class="tab-btn" id="tabbtn-review" role="tab" aria-selected="false" aria-controls="panel-review" onclick="switchTab('review')">
                  <span>Review</span>
                  <span class="tab-badge" id="badge-tab-review" hidden></span>
                </button>
              </div>

              <div class="tab-panel active" id="panel-rtl" role="tabpanel" aria-labelledby="tabbtn-rtl"></div>
              <div class="tab-panel" id="panel-testbench" role="tabpanel" aria-labelledby="tabbtn-testbench"></div>
              <div class="tab-panel" id="panel-eda" role="tabpanel" aria-labelledby="tabbtn-eda"></div>
              <div class="tab-panel" id="panel-architecture" role="tabpanel" aria-labelledby="tabbtn-architecture"></div>
              <div class="tab-panel" id="panel-requirements" role="tabpanel" aria-labelledby="tabbtn-requirements"></div>
              <div class="tab-panel" id="panel-review" role="tabpanel" aria-labelledby="tabbtn-review"></div>
              </div>
            </article>
            </div>
          </div>
        </div>
      </div>

      <!-- Fixed Bottom Composer -->
      <div class="composer-dock">
        <div class="composer-inner">
          <div class="composer-error" id="composer-error" role="alert" hidden>
            <span id="composer-error-text"></span>
            <button type="button" class="btn-secondary" id="retry-btn" onclick="retryLastAction()">Retry</button>
          </div>

          <section class="param-widget" id="param-widget" aria-label="Module parameters and requirements" hidden></section>

          <div class="composer-box" id="composer-box">
            <textarea
              id="spec-text"
              class="composer-textarea"
              rows="2"
              aria-label="Hardware specification"
              spellcheck="false"
              autocomplete="off"
              placeholder="Describe a Verilog module, ports, clocking, and reset behavior…"
              onfocus="expandComposer()"
              oninput="expandComposer(); autoGrowTextarea(this)"
              onkeydown="handleComposerKeydown(event)"
            ></textarea>

            <div class="composer-bar">
              <select id="mode-select" class="profile-select" aria-label="Inference profile" onchange="syncProfileSetting()">
                <option value="flash" selected>RTL FLASH (1.5B Fast)</option>
                <option value="max">RTL MAX (3B)</option>
                <option value="ultra">RTL ULTRA (3B + 1.5B)</option>
                <option value="gemini" disabled>🔒 Gemini Cloud (API Key Required)</option>
              </select>

              <button type="button" class="send-btn" id="run-btn" onclick="startGeneration()" aria-label="Execute pipeline">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/>
                </svg>
                <span id="run-btn-label">Execute</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </main>

    <!-- Right Rail: Separate Run Inspector & Files Widgets (320px) -->
    <aside class="inspector-rail" id="inspector" aria-label="Run inspector and generated files">
      <section class="inspector-card" aria-label="Run inspector">
        <div class="inspector-head">
          <h2 class="inspector-title">Run inspector</h2>
          <button type="button" class="icon-btn" aria-label="Close run inspector" onclick="toggleInspector()">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
            </svg>
          </button>
        </div>

        <div class="inspector-scroll">
          <div class="repair-banner" id="repair-banner" hidden></div>

          <div class="stepper" id="inspector-stepper" aria-label="Agent workflow steps"></div>

          <div class="inspector-block" id="inspector-summary">
            <div class="block-title">Summary</div>
            <div class="summary-row">
              <span>Verdict</span>
              <span class="summary-val" id="sum-verdict">—</span>
            </div>
            <div class="summary-row">
              <span>Total time</span>
              <span class="summary-val" id="sum-time">—</span>
            </div>
            <div class="checks-list" id="sum-checks"></div>
          </div>
        </div>
      </section>

      <section class="files-card" id="inspector-files" aria-label="Generated files">
        <div class="inspector-head">
          <h2 class="inspector-title">Files</h2>
          <span class="files-count-pill" id="files-count">0</span>
        </div>
        <div class="files-scroll">
          <div id="files-list" style="display: flex; flex-direction: column;">
            <div style="font-size: 13px; color: var(--text-secondary); padding: 6px 0;">No artifacts generated yet.</div>
          </div>
        </div>
      </section>
    </aside>
  </div>

  <div class="popover settings-popover" id="settings-popover" role="dialog" aria-label="Workbench settings" hidden>
    <div class="popover-title">Workbench settings</div>
    <div class="popover-row">
      <span class="popover-key">Default model</span>
      <span class="popover-val" id="set-profile">RTL FLASH (1.5B)</span>
    </div>
    <div class="popover-row">
      <span class="popover-key">Max repair loop</span>
      <span class="popover-val">8 iterations</span>
    </div>
    <div class="popover-row">
      <span class="popover-key">EDA host</span>
      <span class="popover-val">Ubuntu WSL2</span>
    </div>
    <div class="popover-row">
      <span class="popover-key">Shortcuts</span>
      <span class="popover-val">Ctrl+K / Ctrl+Enter</span>
    </div>
    <div class="settings-actions">
      <button type="button" class="settings-action-btn" onclick="openAccountModal()">Account</button>
      <button type="button" class="settings-action-btn" onclick="restartDashboard()">Restart dashboard</button>
      <button type="button" class="settings-action-btn danger" onclick="deleteAllRuns(this)">Delete all past executions</button>
    </div>
  </div>

  <div class="account-backdrop" id="account-modal" role="dialog" aria-modal="true" aria-labelledby="account-modal-title" hidden onclick="if (event.target === this) closeAccountModal()">
    <div class="account-modal">
      <div class="account-modal-head">
        <h2 class="account-modal-title" id="account-modal-title">Account &amp; Workspace</h2>
        <button type="button" class="icon-btn" aria-label="Close account modal" onclick="closeAccountModal()">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
        </button>
      </div>
      <div class="param-field">
        <label class="param-label" for="acc-name">Display name</label>
        <input type="text" class="param-input" id="acc-name" value="RTL labs. Engineer" autocomplete="off">
      </div>
      <div class="param-field">
        <label class="param-label" for="acc-org">Organization</label>
        <input type="text" class="param-input" id="acc-org" value="IIT Dharwad" autocomplete="off">
      </div>
      <div class="popover-row">
        <span class="popover-key">Inference Engine</span>
        <span class="popover-val">qwen2.5-coder:1.5b / 3b (Local)</span>
      </div>
      <div class="popover-row">
        <span class="popover-key">EDA Toolchain</span>
        <span class="popover-val">Verilator · Icarus · Yosys</span>
      </div>
      <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:4px;">
        <button type="button" class="btn-secondary" onclick="closeAccountModal()">Close</button>
        <button type="button" class="send-btn" onclick="saveAccountProfile()">Save</button>
      </div>
    </div>
  </div>

  <script>
    const AGENT_DEFS = [
      { key: 'SPEC_ANALYSIS', name: 'Spec Analyst', logNames: ['Specification Analyst'], role: 'Extracts ports, clocks, resets & constraints', fastModel: 'qwen2.5-coder:1.5b', balModel: 'qwen2.5-coder:1.5b', tab: 'requirements' },
      { key: 'ARCHITECTURE_DESIGN', name: 'Architect', logNames: ['Architect'], role: 'Designs registers, FSM states & datapath', fastModel: 'qwen2.5-coder:1.5b', balModel: 'qwen2.5-coder:1.5b', tab: 'architecture' },
      { key: 'RTL_GENERATION', name: 'RTL Coder', logNames: ['RTL Coder'], role: 'Synthesizes Verilog-2001 module', fastModel: 'qwen2.5-coder:1.5b', balModel: 'qwen2.5-coder:3b', tab: 'rtl' },
      { key: 'VERIFICATION_GENERATION', name: 'Verif Engineer', logNames: ['Verification Engineer'], role: 'Writes self-checking testbench & assertions', fastModel: 'qwen2.5-coder:1.5b', balModel: 'qwen2.5-coder:3b', tab: 'testbench' },
      { key: 'SCRIPT_ENGINEER', name: 'Script Engineer', logNames: ['Script Engineer'], role: 'Builds Yosys synthesis script', fastModel: 'Deterministic', balModel: 'Deterministic', tab: 'steps' },
      { key: 'EDA_EXECUTION', name: 'EDA Engine', logNames: ['EDA Engine'], role: 'Runs Verilator, Icarus & Yosys in WSL2', fastModel: 'WSL2 Toolchain', balModel: 'WSL2 Toolchain', tab: 'eda' },
      { key: 'REVIEW', name: 'Reviewer', logNames: ['Reviewer'], role: 'Audits EDA reports for pass/fail verdict', fastModel: 'qwen2.5-coder:1.5b', balModel: 'qwen2.5-coder:1.5b', tab: 'review' },
      { key: 'REFLECTION', name: 'Reflection', logNames: ['Reflection'], role: 'Diagnoses failures & routes repair cycle', fastModel: 'qwen2.5-coder:1.5b', balModel: 'qwen2.5-coder:1.5b', tab: 'steps' }
    ];

    let PRESETS = {
      counter: "Module Name: counter\\nDescription: 4-bit synchronous up-counter with synchronous active-low reset and enable.\\nPort Specifications:\\n- clk: 1-bit input clock\\n- rst_n: 1-bit input synchronous active-low reset\\n- en: 1-bit input enable signal\\n- count: 4-bit output count value"
    };

    let allRuns = [];
    let activeRunId = null;
    let activeRunData = null;
    let activeMode = 'flash';
    let pollInterval = null;
    let elapsedTimer = null;
    let runStartMs = null;
    let lastActiveStage = null;
    let activeTab = 'rtl';
    let rawJsonTabs = { architecture: false, requirements: false, review: false };
    let lastRetryFn = null;

    const isMac = navigator.platform.toUpperCase().indexOf('MAC') >= 0;
    document.getElementById('search-kbd').innerText = isMac ? '⌘ K' : 'Ctrl K';

    function escapeHtml(str) {
      if (str === null || str === undefined) return '';
      return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    function autoGrowTextarea(el) {
      el.style.height = 'auto';
      const maxH = 196;
      el.style.height = Math.min(Math.max(el.scrollHeight, 46), maxH) + 'px';
    }

    function expandComposer() {
      const box = document.getElementById('composer-box');
      if (box) box.classList.remove('is-compact');
    }

    function minimizeComposer() {
      const box = document.getElementById('composer-box');
      const ta = document.getElementById('spec-text');
      if (ta) {
        ta.value = '';
        ta.style.height = '36px';
        ta.blur();
      }
      if (box) box.classList.add('is-compact');
    }

    function syncProfileSetting() {
      const m = document.getElementById('mode-select').value;
      const labels = { flash: 'RTL FLASH (1.5B)', max: 'RTL MAX (3B)', ultra: 'RTL ULTRA (3B + 1.5B)', gemini: 'Gemini 3.5 Flash-Lite (Cloud)' };
      document.getElementById('set-profile').innerText = labels[m] || 'RTL FLASH (1.5B)';
    }

    function showError(msg, retryFn = null) {
      lastRetryFn = retryFn;
      const box = document.getElementById('composer-error');
      document.getElementById('composer-error-text').innerText = msg;
      document.getElementById('retry-btn').hidden = !retryFn;
      box.hidden = false;
    }

    function clearError() {
      lastRetryFn = null;
      document.getElementById('composer-error').hidden = true;
    }

    function retryLastAction() {
      const fn = lastRetryFn;
      clearError();
      if (fn) fn();
    }

    function toggleMenuPopover(popId, btnId) {
      const pop = document.getElementById(popId);
      const btn = document.getElementById(btnId);
      const willOpen = pop.hidden;
      closeAllPopovers();
      if (willOpen) {
        pop.hidden = false;
        btn.setAttribute('aria-expanded', 'true');
      }
    }

    function closeAllPopovers() {
      [['health-popover', 'health-btn'], ['settings-popover', 'settings-btn']].forEach(([p, b]) => {
        const pe = document.getElementById(p);
        const be = document.getElementById(b);
        if (pe) pe.hidden = true;
        if (be) be.setAttribute('aria-expanded', 'false');
      });
    }

    function syncBackdrop() {
      const shell = document.getElementById('app-shell');
      const w = window.innerWidth;
      const mobileOpen = (w <= 800 && !shell.classList.contains('sidebar-collapsed')) ||
                         (w <= 1100 && !shell.classList.contains('inspector-collapsed'));
      document.getElementById('drawer-backdrop').classList.toggle('open', mobileOpen);
    }

    function toggleSidebar() {
      const shell = document.getElementById('app-shell');
      const willOpen = shell.classList.contains('sidebar-collapsed');
      if (willOpen && window.innerWidth <= 1100) {
        shell.classList.add('inspector-collapsed');
      }
      shell.classList.toggle('sidebar-collapsed');
      syncBackdrop();
    }

    function toggleInspector() {
      const shell = document.getElementById('app-shell');
      const willOpen = shell.classList.contains('inspector-collapsed');
      if (willOpen && window.innerWidth <= 800) {
        shell.classList.add('sidebar-collapsed');
      }
      shell.classList.toggle('inspector-collapsed');
      syncBackdrop();
    }

    function closeMobileDrawers() {
      const shell = document.getElementById('app-shell');
      if (window.innerWidth <= 800) shell.classList.add('sidebar-collapsed');
      if (window.innerWidth <= 1100) shell.classList.add('inspector-collapsed');
      syncBackdrop();
    }

    if (window.innerWidth <= 1100) {
      document.getElementById('app-shell').classList.add('inspector-collapsed');
    }
    if (window.innerWidth <= 800) {
      document.getElementById('app-shell').classList.add('sidebar-collapsed');
    }
    window.addEventListener('resize', syncBackdrop);

    document.addEventListener('click', (e) => {
      if (!e.target.closest('.popover') && !e.target.closest('#health-btn') && !e.target.closest('#settings-btn')) {
        closeAllPopovers();
      }
    });

    document.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        const shell = document.getElementById('app-shell');
        if (shell.classList.contains('sidebar-collapsed')) toggleSidebar();
        document.getElementById('runs-search').focus();
      } else if (e.key === 'Escape') {
        closeAllPopovers();
        closeMobileDrawers();
      }
    });

    function handleComposerKeydown(e) {
      if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
        e.preventDefault();
        startGeneration();
      } else if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        startGeneration();
      }
    }

    let selectedCategoryId = null;
    let selectedModuleId = null;
    let paramState = {};
    let resetStyleState = 'async_low';
    let clockEdgeState = 'posedge';
    let extraConstraintState = '';
    let explorerAnimTimer = null;

    function prefersReducedMotion() {
      return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    }

    function getCategoryIcon(iconName) {
      const icons = {
        timer: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2.5"/><path d="M9 2h6"/><path d="M12 2v3"/></svg>',
        route: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="6" cy="6" r="3"/><circle cx="18" cy="18" r="3"/><path d="M9 6h6a3 3 0 0 1 3 3v6"/><path d="M6 9v6a3 3 0 0 0 3 3h6"/></svg>',
        layers: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 12 12 17 22 12"/><polyline points="2 17 12 22 22 17"/></svg>',
        cpu: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2"/><rect x="10" y="10" width="4" height="4"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/></svg>',
        radio: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4.9 19.1C1 15.2 1 8.8 4.9 4.9"/><path d="M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5"/><circle cx="12" cy="12" r="2"/><path d="M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5"/><path d="M19.1 4.9C23 8.8 23 15.1 19.1 19"/></svg>',
        bus: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="6" rx="2"/><rect x="3" y="14" width="18" height="6" rx="2"/><line x1="7" y1="10" x2="7" y2="14"/><line x1="12" y1="10" x2="12" y2="14"/><line x1="17" y1="10" x2="17" y2="14"/></svg>',
        shield: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg>'
      };
      return icons[iconName] || icons.cpu;
    }

    function renderCategoryCards() {
      const grid = document.getElementById('category-grid');
      if (!grid || !Array.isArray(window.RTL_CATEGORIES)) return;
      grid.innerHTML = window.RTL_CATEGORIES.map(cat => `
        <button type="button" role="listitem" class="category-card" onclick="openCategory('${escapeHtml(cat.id)}')" aria-label="Open ${escapeHtml(cat.title)} (${cat.count} Modules)">
          <div>
            <div class="category-card-top">
              <span class="category-icon-wrap">
                <span class="category-icon-box">${getCategoryIcon(cat.iconName)}</span>
                <span class="category-index">${escapeHtml(cat.index)}</span>
              </span>
              <span class="category-count-pill">${cat.count} Modules</span>
            </div>
            <div class="category-card-title" style="margin-top: 12px;">${escapeHtml(cat.title)}</div>
            <div class="category-card-desc" style="margin-top: 4px;">${escapeHtml(cat.summary)}</div>
          </div>
          <div class="category-card-foot">
            <span class="category-arrow" aria-hidden="true">→</span>
          </div>
        </button>
      `).join('');
    }

    function renderCategoryModules(catId) {
      const cat = (window.RTL_CATEGORIES || []).find(c => c.id === catId);
      const mods = (window.RTL_MODULES_CATALOG || []).filter(m => m.categoryId === catId);
      if (!cat) return;
      document.getElementById('subview-title').innerText = `${cat.index} · ${cat.title}`;
      document.getElementById('subview-count').innerText = `${mods.length} Modules`;
      const grid = document.getElementById('modules-grid');
      grid.innerHTML = mods.map((m, idx) => `
        <button
          type="button"
          role="listitem"
          class="module-card ${m.id === selectedModuleId ? 'active' : ''}"
          style="--stagger-i: ${idx}"
          data-module-id="${escapeHtml(m.id)}"
          onclick="selectModule('${escapeHtml(m.id)}')"
          aria-pressed="${m.id === selectedModuleId ? 'true' : 'false'}"
        >
          <div>
            <div class="module-card-top">
              <span class="module-title">${escapeHtml(m.title)}</span>
              <span class="module-num">#${String(m.number).padStart(2, '0')}</span>
            </div>
            <div class="module-desc" style="margin-top: 6px;">${escapeHtml(m.shortDesc)}</div>
          </div>
          <div class="module-tags">
            ${(m.tags || []).map(t => `<span class="module-tag">${escapeHtml(t)}</span>`).join('')}
          </div>
        </button>
      `).join('');
    }

    function openCategory(catId) {
      if (explorerAnimTimer) { clearTimeout(explorerAnimTimer); explorerAnimTimer = null; }
      selectedCategoryId = catId;
      const catView = document.getElementById('category-view');
      const subView = document.getElementById('module-subview');
      const delay = prefersReducedMotion() ? 0 : 200;

      catView.classList.remove('is-entering');
      catView.classList.add('is-leaving');

      explorerAnimTimer = setTimeout(() => {
        catView.hidden = true;
        catView.classList.remove('is-leaving');
        renderCategoryModules(catId);
        subView.hidden = false;
        subView.classList.remove('is-leaving');
        subView.classList.add('is-entering');
        const scroller = document.getElementById('thread-scroll');
        if (scroller) scroller.scrollTo({ top: 0, behavior: prefersReducedMotion() ? 'auto' : 'smooth' });
      }, delay);
    }

    function backToCategories(instant = false) {
      if (explorerAnimTimer) { clearTimeout(explorerAnimTimer); explorerAnimTimer = null; }
      closeParamWidget(false);
      selectedCategoryId = null;

      const catView = document.getElementById('category-view');
      const subView = document.getElementById('module-subview');
      if (instant || subView.hidden) {
        subView.hidden = true;
        subView.classList.remove('is-leaving', 'is-entering');
        catView.hidden = false;
        catView.classList.remove('is-leaving');
        catView.classList.add('is-entering');
        return;
      }

      const delay = prefersReducedMotion() ? 0 : 200;
      subView.classList.remove('is-entering');
      subView.classList.add('is-leaving');

      explorerAnimTimer = setTimeout(() => {
        subView.hidden = true;
        subView.classList.remove('is-leaving');
        catView.hidden = false;
        catView.classList.remove('is-leaving');
        catView.classList.add('is-entering');
      }, delay);
    }

    function getSelectedModule() {
      if (!selectedModuleId || !Array.isArray(window.RTL_MODULES_CATALOG)) return null;
      return window.RTL_MODULES_CATALOG.find(m => m.id === selectedModuleId) || null;
    }

    function initDefaultModuleState(mod) {
      paramState = {};
      (mod.defaultParams || []).forEach(p => {
        paramState[p.key] = p.defaultValue;
      });
      resetStyleState = 'async_low';
      clockEdgeState = 'posedge';
      extraConstraintState = '';
    }

    function selectModule(modId) {
      const mod = (window.RTL_MODULES_CATALOG || []).find(m => m.id === modId);
      if (!mod) return;
      selectedModuleId = modId;
      initDefaultModuleState(mod);
      highlightActiveModuleCard();
      renderParamWidget(mod);
      document.getElementById('param-widget').hidden = false;
      syncModulePromptToComposer();
    }

    function highlightActiveModuleCard() {
      document.querySelectorAll('#modules-grid .module-card').forEach(btn => {
        const isAct = btn.getAttribute('data-module-id') === selectedModuleId;
        btn.classList.toggle('active', isAct);
        btn.setAttribute('aria-pressed', isAct ? 'true' : 'false');
      });
    }

    function renderParamWidget(mod) {
      const widget = document.getElementById('param-widget');
      if (!widget || !mod) return;

      const paramFieldsHtml = (mod.defaultParams || []).map(p => {
        if (p.type === 'select') {
          const opts = (p.options || []).map(o =>
            `<option value="${escapeHtml(o.value)}" ${String(paramState[p.key]) === String(o.value) ? 'selected' : ''}>${escapeHtml(o.label)}</option>`
          ).join('');
          return `
            <div class="param-field">
              <label class="param-label" for="pw-param-${escapeHtml(p.key)}">${escapeHtml(p.label)}</label>
              <select class="param-select" id="pw-param-${escapeHtml(p.key)}" onchange="onWidgetParamChange('${escapeHtml(p.key)}', this.value, 'select')">
                ${opts}
              </select>
            </div>
          `;
        }
        return `
          <div class="param-field">
            <label class="param-label" for="pw-param-${escapeHtml(p.key)}">${escapeHtml(p.label)}</label>
            <input
              type="number"
              class="param-input"
              id="pw-param-${escapeHtml(p.key)}"
              value="${escapeHtml(paramState[p.key])}"
              ${p.min !== undefined ? `min="${p.min}"` : ''}
              ${p.max !== undefined ? `max="${p.max}"` : ''}
              oninput="onWidgetParamChange('${escapeHtml(p.key)}', this.value, 'number', ${p.min ?? 'null'}, ${p.max ?? 'null'}, false)"
              onchange="onWidgetParamChange('${escapeHtml(p.key)}', this.value, 'number', ${p.min ?? 'null'}, ${p.max ?? 'null'}, true)"
            >
          </div>
        `;
      }).join('');

      widget.innerHTML = `
        <div class="param-widget-head">
          <div class="param-widget-title-wrap">
            <span class="param-widget-title">${escapeHtml(mod.title)}</span>
            <code class="module-id-pill">${escapeHtml(mod.id)}</code>
          </div>
          <div class="param-widget-actions">
            <button type="button" class="param-action-btn" onclick="resetModuleDefaults()">Reset Defaults</button>
            <button type="button" class="param-action-btn" aria-label="Close Widget" onclick="closeParamWidget(true)">Close Widget (×)</button>
          </div>
        </div>
        <div class="param-grid">
          ${paramFieldsHtml}
          <div class="param-field">
            <label class="param-label" for="pw-reset-style">Reset Polarity &amp; Style</label>
            <select class="param-select" id="pw-reset-style" onchange="onResetStyleChange(this.value)">
              <option value="async_low" ${resetStyleState === 'async_low' ? 'selected' : ''}>Active-Low Async Reset (negedge rst_n)</option>
              <option value="sync_low" ${resetStyleState === 'sync_low' ? 'selected' : ''}>Active-Low Sync Reset (rst_n)</option>
              <option value="sync_high" ${resetStyleState === 'sync_high' ? 'selected' : ''}>Active-High Sync Reset (rst)</option>
            </select>
          </div>
          <div class="param-field">
            <label class="param-label" for="pw-clock-edge">Clock Edge</label>
            <select class="param-select" id="pw-clock-edge" onchange="onClockEdgeChange(this.value)">
              <option value="posedge" ${clockEdgeState === 'posedge' ? 'selected' : ''}>Rising Edge (posedge clk)</option>
              <option value="negedge" ${clockEdgeState === 'negedge' ? 'selected' : ''}>Falling Edge (negedge clk)</option>
            </select>
          </div>
        </div>
        <div class="param-extra-row">
          <label class="param-label" for="pw-extra-constraint">Optional custom requirement / port tweak</label>
          <input
            type="text"
            class="param-input"
            id="pw-extra-constraint"
            value="${escapeHtml(extraConstraintState)}"
            placeholder='Extra constraint / port tweak, e.g. "Add active-high overflow error flag"'
            oninput="onExtraConstraintChange(this.value)"
            autocomplete="off"
          >
        </div>
      `;
    }

    function onWidgetParamChange(key, rawVal, type, minVal, maxVal, clampNow) {
      const mod = getSelectedModule();
      if (!mod) return;
      if (type === 'number') {
        if (rawVal === '' && !clampNow) return;
        let num = Number(rawVal);
        if (!Number.isFinite(num)) {
          const def = (mod.defaultParams || []).find(p => p.key === key);
          num = def ? Number(def.defaultValue) : 1;
        }
        if (clampNow) {
          if (minVal !== null && num < minVal) num = minVal;
          if (maxVal !== null && num > maxVal) num = maxVal;
          const inp = document.getElementById(`pw-param-${key}`);
          if (inp) inp.value = String(num);
        }
        paramState[key] = num;
      } else {
        paramState[key] = rawVal;
      }
      syncModulePromptToComposer();
    }

    function onResetStyleChange(val) {
      resetStyleState = val || 'async_low';
      syncModulePromptToComposer();
    }

    function onClockEdgeChange(val) {
      clockEdgeState = val || 'posedge';
      syncModulePromptToComposer();
    }

    function onExtraConstraintChange(val) {
      extraConstraintState = val || '';
      syncModulePromptToComposer();
    }

    function syncModulePromptToComposer() {
      const mod = getSelectedModule();
      if (!mod || typeof mod.buildPrompt !== 'function') return;
      const ta = document.getElementById('spec-text');
      if (!ta) return;
      expandComposer();
      ta.value = mod.buildPrompt(paramState, resetStyleState, clockEdgeState, extraConstraintState);
      autoGrowTextarea(ta);
    }

    function resetModuleDefaults() {
      const mod = getSelectedModule();
      if (!mod) return;
      initDefaultModuleState(mod);
      renderParamWidget(mod);
      syncModulePromptToComposer();
    }

    function closeParamWidget(clearSelection = true) {
      const widget = document.getElementById('param-widget');
      if (widget) {
        widget.hidden = true;
        widget.innerHTML = '';
      }
      if (clearSelection) {
        selectedModuleId = null;
        highlightActiveModuleCard();
      } else {
        selectedModuleId = null;
      }
    }

    function startNewRun() {
      if (pollInterval) { clearInterval(pollInterval); pollInterval = null; }
      if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null; }
      activeRunId = null;
      activeRunData = null;
      lastActiveStage = null;
      document.getElementById('empty-state').hidden = false;
      document.getElementById('run-thread').hidden = true;
      const av = document.getElementById('assistant-avatar');
      if (av) av.classList.remove('is-spinning');
      expandComposer();
      const ta = document.getElementById('spec-text');
      if (ta) {
        ta.value = '';
        ta.style.height = '46px';
      }
      backToCategories(true);
      renderRunsList();
      renderInspector(null);
      closeMobileDrawers();
      if (ta) ta.focus();
    }

    function formatRunTime(mtimeSec) {
      if (!mtimeSec) return '';
      const d = new Date(mtimeSec * 1000);
      return new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }).format(d);
    }

    function parseLogSeconds(timeStr) {
      if (!timeStr) return null;
      const parts = timeStr.split(':').map(Number);
      if (parts.length !== 3 || parts.some(isNaN)) return null;
      return parts[0] * 3600 + parts[1] * 60 + parts[2];
    }

    function computeDurations(logs) {
      const durations = {};
      if (!Array.isArray(logs) || logs.length === 0) return { totalSec: null, perAgent: durations };
      const firstSec = parseLogSeconds(logs[0].time);
      const lastSec = parseLogSeconds(logs[logs.length - 1].time);
      let totalSec = (firstSec !== null && lastSec !== null) ? (lastSec - firstSec) : null;
      if (totalSec !== null && totalSec < 0) totalSec += 86400;

      const spans = {};
      logs.forEach(l => {
        const sec = parseLogSeconds(l.time);
        if (sec === null) return;
        AGENT_DEFS.forEach(def => {
          if (def.logNames.includes(l.agent)) {
            if (!spans[def.key]) spans[def.key] = { start: sec, end: sec };
            else spans[def.key].end = sec;
          }
        });
      });
      Object.keys(spans).forEach(k => {
        let diff = spans[k].end - spans[k].start;
        if (diff < 0) diff += 86400;
        durations[k] = diff;
      });
      return { totalSec, perAgent: durations };
    }

    async function initSystem() {
      renderCategoryCards();
      renderInspector(null);
      try {
        const [presetsRes, statusRes] = await Promise.all([
          fetch('/api/presets'),
          fetch('/api/system/status')
        ]);
        if (presetsRes.ok) {
          const loaded = await presetsRes.json();
          if (Object.keys(loaded).length > 0) PRESETS = loaded;
        }
        if (statusRes.ok) {
          const st = await statusRes.json();
          document.getElementById('pop-wsl').innerText = st.wsl_ready ? 'Active' : 'Offline';
          document.getElementById('pop-primary').innerText = st.cloud_mode ? (st.gemini_model || 'gemini-3.5-flash-lite') : (st.primary_model || 'qwen2.5-coder:3b');
          document.getElementById('pop-fast').innerText = st.cloud_mode ? (st.gemini_model || 'gemini-3.5-flash-lite') : (st.fast_model || 'qwen2.5-coder:1.5b');
          document.getElementById('pop-ollama').innerText = st.ollama_online ? 'Online' : 'Offline';

          const modeSel = document.getElementById('mode-select');
          if (modeSel && st.cloud_mode) {
            for (const opt of modeSel.options) {
              if (opt.value === 'gemini') {
                opt.disabled = false;
                opt.text = 'Gemini 3.5 Flash-Lite (Cloud)';
              } else {
                opt.disabled = true;
                if (!opt.text.startsWith('🔒')) opt.text = '🔒 ' + opt.text + ' (Local Locked)';
              }
            }
            modeSel.value = 'gemini';
            syncProfileSetting();
          }
        }
      } catch (e) {
        // Environment popover remains available with default labels
      }
      await fetchRuns();
    }

    async function fetchRuns() {
      const container = document.getElementById('runs-list');
      try {
        const res = await fetch('/api/runs');
        if (!res.ok) throw new Error('HTTP ' + res.status);
        allRuns = await res.json();
        renderRunsList();
      } catch (e) {
        container.innerHTML = `<div class="panel-empty">Unable to load past runs.<br><button type="button" class="mini-btn" style="margin-top:8px;" onclick="fetchRuns()">Retry</button></div>`;
      }
    }

    function renderRunsList() {
      const q = (document.getElementById('runs-search').value || '').trim().toLowerCase();
      const filtered = allRuns.filter(r =>
        (r.display_name || r.run_id).toLowerCase().includes(q) ||
        r.run_id.toLowerCase().includes(q) ||
        (r.status || '').toLowerCase().includes(q)
      );
      document.getElementById('runs-count').innerText = String(filtered.length);
      const container = document.getElementById('runs-list');

      if (filtered.length === 0) {
        container.innerHTML = `<div class="panel-empty">${q ? 'No matching runs.' : 'No past executions yet.'}</div>`;
        return;
      }

      container.innerHTML = filtered.map(r => {
        const stRaw = (r.status || 'UNKNOWN').toUpperCase();
        const isPass = stRaw === 'PASS' || stRaw === 'SUCCESS';
        const isRun = stRaw === 'RUNNING';
        const isFail = stRaw === 'FAIL' || stRaw === 'FAILED' || stRaw === 'HUMAN_ESCALATION';
        const cls = isPass ? 'pass' : (isRun ? 'running' : (isFail ? 'fail' : ''));
        const label = isPass ? 'PASS' : (isRun ? 'RUNNING' : (isFail ? 'FAIL' : stRaw));
        const showName = r.display_name || r.run_id;
        return `
          <button type="button" role="listitem" class="run-item ${r.run_id === activeRunId ? 'active' : ''}" onclick="selectRun('${escapeHtml(r.run_id)}')" title="${escapeHtml(r.run_id)}">
            <div class="run-item-top">
              <span class="run-item-id">${escapeHtml(showName)}</span>
              <span class="run-item-status ${cls}">
                <span class="dot ${cls}" aria-hidden="true"></span>
                <span>${escapeHtml(label)}</span>
              </span>
            </div>
            <span class="run-item-time">${escapeHtml(formatRunTime(r.mtime))}</span>
          </button>
        `;
      }).join('');
    }

    function selectRun(runId) {
      clearError();
      activeRunId = runId;
      lastActiveStage = null;
      if (pollInterval) { clearInterval(pollInterval); pollInterval = null; }
      if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null; }

      const runMeta = allRuns.find(r => r.run_id === runId);
      const showName = (runMeta && runMeta.display_name) || runId;

      document.getElementById('empty-state').hidden = true;
      document.getElementById('run-thread').hidden = false;
      document.getElementById('chat-guide-body').hidden = true;
      document.getElementById('run-pipeline-body').hidden = false;
      document.getElementById('wave-btn').hidden = false;
      closeParamWidget(true);
      document.getElementById('card-run-id').innerText = showName;
      document.getElementById('bubble-spec-text').innerText = 'Loading specification…';
      showResultSkeletons();

      renderRunsList();
      closeMobileDrawers();

      pollLiveStatus(runId);
      pollInterval = setInterval(() => pollLiveStatus(runId), 700);
    }

    function showResultSkeletons() {
      const skel = '<div class="doc-stack"><div class="skeleton" style="width:45%"></div><div class="skeleton" style="height:120px"></div></div>';
      ['rtl', 'testbench', 'eda', 'architecture', 'requirements', 'review'].forEach(t => {
        document.getElementById(`panel-${t}`).innerHTML = skel;
      });
    }

    function renderChatGuide(result, spec) {
      const av = document.getElementById('assistant-avatar');
      if (av) av.classList.remove('is-spinning');
      document.getElementById('empty-state').hidden = true;
      document.getElementById('run-thread').hidden = false;
      document.getElementById('run-pipeline-body').hidden = true;
      document.getElementById('wave-btn').hidden = true;
      document.getElementById('bubble-spec-text').innerText = spec;
      document.getElementById('card-run-id').innerText = result.title || 'RTL labs. Assistant';
      document.getElementById('card-elapsed').innerText = '0s';
      const fill = document.getElementById('run-progress-fill');
      fill.style.width = '100%';
      fill.className = 'run-card-progress-fill pass';
      const pill = document.getElementById('card-status-pill');
      const dot = document.getElementById('card-status-dot');
      pill.className = 'status-pill pass';
      dot.className = 'dot pass';
      document.getElementById('card-status-text').innerText = 'Guide';

      const body = document.getElementById('chat-guide-body');
      body.hidden = false;
      const stepsHtml = (result.steps || []).map(s => `<li>${escapeHtml(s)}</li>`).join('');
      const examplesHtml = (result.examples || []).map(ex =>
        `<button type="button" class="btn-secondary" onclick="useGuideExample('${escapeHtml(ex.cat)}', '${escapeHtml(ex.mod)}')">${escapeHtml(ex.label)}</button>`
      ).join('');
      body.innerHTML = `
        <p class="chat-guide-lead">${escapeHtml(result.intro || '')}</p>
        ${result.answer ? `<div class="chat-guide-box"><div class="chat-guide-box-title">Answer</div><div style="white-space:pre-wrap;font-size:13px;">${escapeHtml(result.answer)}</div></div>` : ''}
        <div class="chat-guide-box">
          <div class="chat-guide-box-title">How to build &amp; verify hardware here</div>
          <ol class="chat-guide-list">${stepsHtml}</ol>
        </div>
        <div class="chat-guide-actions">
          <button type="button" class="btn-secondary" onclick="startNewRun()">Browse 7 Categories (50 Modules)</button>
          ${examplesHtml}
        </div>
      `;
    }

    function useGuideExample(catId, modId) {
      startNewRun();
      if (catId && modId) {
        openCategory(catId);
        setTimeout(() => selectModule(modId), 240);
      }
    }

    async function startGeneration() {
      const ta = document.getElementById('spec-text');
      const spec = ta.value.trim();
      if (!spec) {
        showError('Enter a hardware specification or select a preset.');
        ta.focus();
        return;
      }

      clearError();
      activeMode = document.getElementById('mode-select').value || 'flash';
      const btn = document.getElementById('run-btn');
      btn.disabled = true;
      document.getElementById('run-btn-label').innerText = 'Running…';

      try {
        const res = await fetch('/api/runs', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ spec_text: spec, mode: activeMode })
        });
        if (!res.ok) throw new Error('Server returned HTTP ' + res.status);
        const result = await res.json();

        closeParamWidget(true);
        minimizeComposer();

        if (result.type === 'chat') {
          activeRunId = null;
          renderInspector(null);
          renderChatGuide(result, spec);
          btn.disabled = false;
          document.getElementById('run-btn-label').innerText = 'Execute';
          return;
        }

        if (!result.run_id) throw new Error('No run_id returned');

        activeRunId = result.run_id;
        lastActiveStage = null;
        runStartMs = Date.now();
        document.getElementById('empty-state').hidden = true;
        document.getElementById('run-thread').hidden = false;
        document.getElementById('chat-guide-body').hidden = true;
        document.getElementById('run-pipeline-body').hidden = false;
        document.getElementById('wave-btn').hidden = false;
        const av = document.getElementById('assistant-avatar');
        if (av) av.classList.add('is-spinning');
        document.getElementById('card-run-id').innerText = result.display_name || result.run_id;
        document.getElementById('bubble-spec-text').innerText = spec;
        showResultSkeletons();

        if (elapsedTimer) clearInterval(elapsedTimer);
        elapsedTimer = setInterval(() => {
          if (runStartMs) {
            const s = Math.floor((Date.now() - runStartMs) / 1000);
            document.getElementById('card-elapsed').innerText = s + 's';
          }
        }, 1000);

        await fetchRuns();
        if (pollInterval) clearInterval(pollInterval);
        pollLiveStatus(result.run_id);
        pollInterval = setInterval(() => pollLiveStatus(result.run_id), 600);
      } catch (e) {
        btn.disabled = false;
        document.getElementById('run-btn-label').innerText = 'Execute';
        showError('Failed to start pipeline: ' + e.message, startGeneration);
      }
    }

    async function pollLiveStatus(runId) {
      try {
        const res = await fetch(`/api/runs/${runId}/live`);
        if (!res.ok) throw new Error('HTTP ' + res.status);
        const data = await res.json();
        if (activeRunId !== runId) return;

        activeRunData = data;
        renderRunView(data);

        const isTerminal = ['SUCCESS', 'COMPLETED', 'HUMAN_ESCALATION', 'FAILED', 'CANCELLED'].includes(data.status);
        if (isTerminal) {
          if (pollInterval) { clearInterval(pollInterval); pollInterval = null; }
          if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null; }
          const btn = document.getElementById('run-btn');
          btn.disabled = false;
          document.getElementById('run-btn-label').innerText = 'Execute';
          await fetchRuns();
        } else {
          const btn = document.getElementById('run-btn');
          btn.disabled = true;
          document.getElementById('run-btn-label').innerText = 'Running…';
        }
      } catch (e) {
        showError('Lost connection while polling run status: ' + e.message, () => pollLiveStatus(runId));
      }
    }

    function renderRunView(data) {
      const art = data.artifacts || {};
      const runMeta = allRuns.find(r => r.run_id === data.run_id);
      const showName = data.display_name || (runMeta && runMeta.display_name) || data.run_id;
      const specDisplay = art.spec_text || (art.requirements && art.requirements.summary) || `Hardware specification for ${showName}`;
      document.getElementById('bubble-spec-text').innerText = specDisplay;
      document.getElementById('card-run-id').innerText = showName;

      // Progress & Status Pill
      const pct = data.progress_percent ?? 10;
      const fill = document.getElementById('run-progress-fill');
      fill.style.width = `${pct}%`;

      const pill = document.getElementById('card-status-pill');
      const dot = document.getElementById('card-status-dot');
      const stText = document.getElementById('card-status-text');
      const av = document.getElementById('assistant-avatar');
      const st = data.status || 'RUNNING';
      const revStatus = art.review && art.review.status;

      pill.className = 'status-pill';
      dot.className = 'dot';
      fill.className = 'run-card-progress-fill';

      if (st === 'SUCCESS' || (st === 'COMPLETED' && revStatus === 'PASS')) {
        pill.classList.add('pass'); dot.classList.add('pass'); fill.classList.add('pass');
        stText.innerText = 'Passed';
        if (av) av.classList.remove('is-spinning');
      } else if (st === 'FAILED' || st === 'HUMAN_ESCALATION' || st === 'CANCELLED' || (st === 'COMPLETED' && revStatus === 'FAIL')) {
        pill.classList.add('fail'); dot.classList.add('fail'); fill.classList.add('fail');
        stText.innerText = st === 'HUMAN_ESCALATION' ? 'Escalated' : (st === 'CANCELLED' ? 'Stopped' : 'Failed');
        if (av) av.classList.remove('is-spinning');
      } else if (st === 'COMPLETED') {
        stText.innerText = 'Completed';
        if (av) av.classList.remove('is-spinning');
      } else if (data.iteration > 0) {
        pill.classList.add('repair'); dot.classList.add('running');
        stText.innerText = `Repairing (Attempt ${data.iteration + 1})`;
        if (av) av.classList.add('is-spinning');
      } else {
        pill.classList.add('running'); dot.classList.add('running');
        stText.innerText = data.active_agent ? `${data.active_agent}…` : 'Generating…';
        if (av) av.classList.add('is-spinning');
      }

      const { totalSec, perAgent } = computeDurations(data.logs || []);
      if (totalSec !== null && st !== 'RUNNING') {
        document.getElementById('card-elapsed').innerText = `${totalSec}s`;
      }

      renderLogsAccordion(data.logs || []);
      renderResultsTabs(data);
      renderInspector(data, totalSec, perAgent);
    }

    function toggleStepsAccordion() {
      const btn = document.getElementById('steps-toggle');
      const body = document.getElementById('steps-body');
      const expanded = btn.getAttribute('aria-expanded') === 'true';
      btn.setAttribute('aria-expanded', expanded ? 'false' : 'true');
      body.hidden = expanded;
    }

    function renderLogsAccordion(logs, highlightAgents = []) {
      const body = document.getElementById('steps-body');
      document.getElementById('steps-count-label').innerText = `${logs.length} events`;
      if (logs.length === 0) {
        body.innerHTML = '<div style="font-size:13px;color:var(--text-secondary);padding:6px 0;">No live events recorded for this run.</div>';
        return;
      }
      body.innerHTML = logs.map(l => {
        const hl = highlightAgents.includes(l.agent) ? ' highlight' : '';
        return `
          <div class="step-log-row${hl}">
            <span class="step-log-time">[${escapeHtml(l.time)}]</span>
            <span class="step-log-agent">${escapeHtml(l.agent)}</span>
            <span class="step-log-msg">${escapeHtml(l.message)}</span>
          </div>
        `;
      }).join('');
      body.scrollTop = body.scrollHeight;
    }

    function switchTab(name) {
      activeTab = name;
      const order = ['rtl', 'testbench', 'eda', 'architecture', 'requirements', 'review'];
      order.forEach(t => {
        const btn = document.getElementById(`tabbtn-${t}`);
        const panel = document.getElementById(`panel-${t}`);
        if (btn) btn.setAttribute('aria-selected', t === name ? 'true' : 'false');
        if (panel) panel.classList.toggle('active', t === name);
      });
    }

    function handleTabKeydown(e) {
      const order = ['rtl', 'testbench', 'eda', 'architecture', 'requirements', 'review'];
      const idx = order.indexOf(activeTab);
      if (idx === -1) return;
      let next = null;
      if (e.key === 'ArrowRight') next = order[(idx + 1) % order.length];
      else if (e.key === 'ArrowLeft') next = order[(idx - 1 + order.length) % order.length];
      else if (e.key === 'Home') next = order[0];
      else if (e.key === 'End') next = order[order.length - 1];
      if (next) {
        e.preventDefault();
        switchTab(next);
        document.getElementById(`tabbtn-${next}`).focus();
      }
    }

    function highlightVerilog(code) {
      const kwSet = new Set(['module','endmodule','input','output','inout','wire','reg','logic','always','begin','end','if','else','case','endcase','default','for','integer','localparam','parameter','assign','posedge','negedge','initial']);
      const tokRe = /(&quot;[^&]*?&quot;|`\w+|\$\w+|\b\d+'[bdhBDH][0-9a-fA-FxXzZ_]+\b|\b\d+\b|\b[a-zA-Z_][a-zA-Z0-9_]*\b)/g;
      return code.split('\n').map((line, i) => {
        const escaped = escapeHtml(line);
        const cmtIdx = escaped.indexOf('//');
        const mainRaw = cmtIdx >= 0 ? escaped.slice(0, cmtIdx) : escaped;
        const cmtPart = cmtIdx >= 0 ? `<span class="tok-cmt">${escaped.slice(cmtIdx)}</span>` : '';
        const mainPart = mainRaw.replace(tokRe, (m) => {
          if (m.startsWith('&quot;')) return `<span class="tok-str">${m}</span>`;
          if (m.startsWith('`') || m.startsWith('$')) return `<span class="tok-dir">${m}</span>`;
          if (/^\d/.test(m)) return `<span class="tok-num">${m}</span>`;
          if (kwSet.has(m)) return `<span class="tok-kw">${m}</span>`;
          return m;
        });
        return `<tr><td class="code-ln">${i + 1}</td><td class="code-line">${mainPart}${cmtPart}</td></tr>`;
      }).join('');
    }

    function downloadArtifactFmt(key, fmt = 'native') {
      const item = window._artifactStore[key];
      if (!item) return;
      downloadAsFormat(item.content, item.filename, fmt);
    }

    function renderCodeViewer(code, filename, emptyText) {
      if (!code) return `<div class="panel-empty">${escapeHtml(emptyText)}</div>`;
      const storeKey = `code_${filename.replace(/[^a-zA-Z0-9_]/g, '_')}`;
      window._artifactStore[storeKey] = { filename, content: code };
      return `
        <div class="code-shell">
          <div class="code-toolbar">
            <span class="code-filename">${escapeHtml(filename)}</span>
            <div class="code-toolbar-actions">
              <button type="button" class="toolbar-btn" onclick="copyArtifact('${storeKey}', this)">Copy</button>
              <button type="button" class="toolbar-btn" onclick="downloadArtifactFmt('${storeKey}', 'native')">.v</button>
              <button type="button" class="toolbar-btn" onclick="downloadArtifactFmt('${storeKey}', 'md')">.md</button>
              <button type="button" class="toolbar-btn" onclick="downloadArtifactFmt('${storeKey}', 'doc')">.doc</button>
              <button type="button" class="toolbar-btn" onclick="downloadArtifactFmt('${storeKey}', 'pdf')">.pdf</button>
              <button type="button" class="toolbar-btn" onclick="downloadArtifactFmt('${storeKey}', 'txt')">.txt</button>
            </div>
          </div>
          <div class="code-scroll">
            <table class="code-table"><tbody>${highlightVerilog(code)}</tbody></table>
          </div>
        </div>
      `;
    }

    window._artifactStore = {};

    function fallbackCopyText(text) {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy'); } catch (e) {}
      ta.remove();
    }

    function copyRawText(text, btnEl) {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).catch(() => fallbackCopyText(text));
      } else {
        fallbackCopyText(text);
      }
      if (btnEl) {
        const orig = btnEl.innerText;
        btnEl.innerText = 'Copied';
        setTimeout(() => { btnEl.innerText = orig; }, 1400);
      }
    }

    function copyTextEncoded(encoded, btnEl) {
      copyRawText(decodeURIComponent(encoded), btnEl);
    }

    function copyArtifact(key, btnEl) {
      const item = window._artifactStore[key];
      if (!item) return;
      copyRawText(item.content, btnEl);
    }

    function buildWordDocBlob(title, text) {
      const escaped = escapeHtml(text).replace(/\n/g, '<br>');
      const html = `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title></head><body style="font-family:Segoe UI,Arial,sans-serif;font-size:11pt;line-height:1.5;"><h2>${escapeHtml(title)}</h2><pre style="font-family:Consolas,monospace;font-size:10pt;white-space:pre-wrap;">${escaped}</pre></body></html>`;
      return new Blob(['\ufeff', html], { type: 'application/msword' });
    }

    function buildSimplePdfBlob(title, text) {
      const cleanLines = (`${title}\n${'='.repeat(Math.min(60, title.length))}\n\n` + text)
        .replace(/\r/g, '')
        .split('\n');
      const wrapped = [];
      cleanLines.forEach(ln => {
        if (ln.length <= 92) wrapped.push(ln);
        else {
          for (let i = 0; i < ln.length; i += 92) wrapped.push(ln.slice(i, i + 92));
        }
      });
      const pages = [];
      for (let i = 0; i < wrapped.length; i += 52) pages.push(wrapped.slice(i, i + 52));
      if (pages.length === 0) pages.push(['(Empty)']);

      const escPdf = s => s.replace(/\\/g, '\\\\').replace(/\(/g, '\\(').replace(/\)/g, '\\)').replace(/[^\x20-\x7E]/g, '?');
      const objs = [];
      const pageIds = [];
      const fontId = 3 + pages.length * 2;
      pages.forEach((pg, idx) => {
        const pageId = 3 + idx * 2;
        const contentId = pageId + 1;
        pageIds.push(pageId);
        const streamBody = 'BT\n/F1 9 Tf\n44 756 Td\n13 TL\n' + pg.map((l, li) => (li === 0 ? `(${escPdf(l)}) Tj` : `T* (${escPdf(l)}) Tj`)).join('\n') + '\nET';
        objs.push({ id: pageId, body: `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 ${fontId} 0 R >> >> /Contents ${contentId} 0 R >>` });
        objs.push({ id: contentId, body: `<< /Length ${streamBody.length} >>\nstream\n${streamBody}\nendstream` });
      });

      let pdf = '%PDF-1.4\n';
      const offsets = {};
      const addObj = (id, body) => {
        offsets[id] = pdf.length;
        pdf += `${id} 0 obj\n${body}\nendobj\n`;
      };
      addObj(1, '<< /Type /Catalog /Pages 2 0 R >>');
      addObj(2, `<< /Type /Pages /Kids [${pageIds.map(id => `${id} 0 R`).join(' ')}] /Count ${pageIds.length} >>`);
      objs.forEach(o => addObj(o.id, o.body));
      addObj(fontId, '<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>');
      const xrefPos = pdf.length;
      const maxId = fontId;
      pdf += `xref\n0 ${maxId + 1}\n0000000000 65535 f \n`;
      for (let id = 1; id <= maxId; id++) {
        pdf += String(offsets[id]).padStart(10, '0') + ' 00000 n \n';
      }
      pdf += `trailer\n<< /Size ${maxId + 1} /Root 1 0 R >>\nstartxref\n${xrefPos}\n%%EOF`;
      return new Blob([pdf], { type: 'application/pdf' });
    }

    function triggerBlobDownload(blob, filename) {
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    function downloadAsFormat(text, baseFilename, fmt) {
      const stem = baseFilename.replace(/\.[^.]+$/, '');
      if (fmt === 'doc') {
        triggerBlobDownload(buildWordDocBlob(baseFilename, text), `${stem}.doc`);
      } else if (fmt === 'pdf') {
        triggerBlobDownload(buildSimplePdfBlob(baseFilename, text), `${stem}.pdf`);
      } else if (fmt === 'md') {
        const md = `# ${baseFilename}\n\n\`\`\`\n${text}\n\`\`\`\n`;
        triggerBlobDownload(new Blob([md], { type: 'text/markdown;charset=utf-8' }), `${stem}.md`);
      } else if (fmt === 'txt') {
        triggerBlobDownload(new Blob([text], { type: 'text/plain;charset=utf-8' }), `${stem}.txt`);
      } else {
        triggerBlobDownload(new Blob([text], { type: 'text/plain;charset=utf-8' }), baseFilename);
      }
    }

    function downloadTextEncoded(encoded, filename, selectId = null) {
      const fmt = selectId && document.getElementById(selectId) ? document.getElementById(selectId).value : 'native';
      downloadAsFormat(decodeURIComponent(encoded), filename, fmt);
    }

    function downloadArtifact(key, selectId = null) {
      const item = window._artifactStore[key];
      if (!item) return;
      const fmt = selectId && document.getElementById(selectId) ? document.getElementById(selectId).value : 'native';
      downloadAsFormat(item.content, item.filename, fmt);
    }

    function openAccountModal() {
      closeAllPopovers();
      const savedName = localStorage.getItem('rtl_acc_name');
      const savedOrg = localStorage.getItem('rtl_acc_org');
      if (savedName) document.getElementById('acc-name').value = savedName;
      if (savedOrg) document.getElementById('acc-org').value = savedOrg;
      document.getElementById('account-modal').hidden = false;
    }

    function closeAccountModal() {
      document.getElementById('account-modal').hidden = true;
    }

    function saveAccountProfile() {
      localStorage.setItem('rtl_acc_name', document.getElementById('acc-name').value.trim() || 'RTL labs. Engineer');
      localStorage.setItem('rtl_acc_org', document.getElementById('acc-org').value.trim() || 'IIT Dharwad');
      closeAccountModal();
    }

    async function restartDashboard() {
      closeAllPopovers();
      if (pollInterval) { clearInterval(pollInterval); pollInterval = null; }
      if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null; }
      activeRunId = null;
      activeRunData = null;
      try { await fetch('/api/system/restart', { method: 'POST' }); } catch (e) {}
      startNewRun();
      await fetchRuns();
      window.location.reload();
    }

    let deleteConfirmArmed = false;

    async function deleteAllRuns(btnEl) {
      if (!deleteConfirmArmed) {
        deleteConfirmArmed = true;
        if (btnEl) btnEl.innerText = 'Click again to confirm delete';
        setTimeout(() => {
          deleteConfirmArmed = false;
          if (btnEl) btnEl.innerText = 'Delete all past executions';
        }, 4000);
        return;
      }
      deleteConfirmArmed = false;
      if (btnEl) btnEl.innerText = 'Deleting…';
      closeAllPopovers();
      try {
        const res = await fetch('/api/runs', { method: 'DELETE' });
        if (!res.ok) throw new Error('HTTP ' + res.status);
        allRuns = [];
        startNewRun();
        await fetchRuns();
      } catch (e) {
        showError('Failed to delete past executions: ' + e.message);
      } finally {
        if (btnEl) btnEl.innerText = 'Delete all past executions';
      }
    }

    function renderEdaLogs(text) {
      if (!text) return { html: '<div class="panel-empty">No EDA execution logs yet.</div>', errCount: 0, warnCount: 0 };
      let errCount = 0;
      let warnCount = 0;
      const linesHtml = text.split('\n').map(line => {
        const low = line.toLowerCase();
        const isErr = (low.includes('%error') || low.includes('error:') || low.includes('fatal:') || low.includes('(fail)')) && !low.includes('0 error');
        const isWarn = !isErr && (low.includes('%warning') || low.includes('warning:')) && !low.includes('0 warning');
        if (isErr) {
          errCount++;
          return `<div class="eda-line err"><span class="eda-tag">[ERROR]</span>${escapeHtml(line)}</div>`;
        }
        if (isWarn) {
          warnCount++;
          return `<div class="eda-line warn"><span class="eda-tag">[WARN]</span>${escapeHtml(line)}</div>`;
        }
        return `<div class="eda-line">${escapeHtml(line)}</div>`;
      }).join('');
      window._artifactStore['tab_eda'] = { filename: 'eda_reports.log', content: text };
      const html = `
        <div class="code-shell">
          <div class="code-toolbar">
            <span class="code-filename">eda_reports.log</span>
            <div class="code-toolbar-actions">
              <button type="button" class="toolbar-btn" onclick="copyArtifact('tab_eda', this)">Copy</button>
              <button type="button" class="toolbar-btn" onclick="downloadArtifactFmt('tab_eda', 'native')">.log</button>
              <button type="button" class="toolbar-btn" onclick="downloadArtifactFmt('tab_eda', 'md')">.md</button>
              <button type="button" class="toolbar-btn" onclick="downloadArtifactFmt('tab_eda', 'doc')">.doc</button>
              <button type="button" class="toolbar-btn" onclick="downloadArtifactFmt('tab_eda', 'pdf')">.pdf</button>
              <button type="button" class="toolbar-btn" onclick="downloadArtifactFmt('tab_eda', 'txt')">.txt</button>
            </div>
          </div>
          <div class="eda-scroll">${linesHtml}</div>
        </div>
      `;
      return { html, errCount, warnCount };
    }

    function toggleRawJson(tabKey) {
      rawJsonTabs[tabKey] = !rawJsonTabs[tabKey];
      if (activeRunData) renderResultsTabs(activeRunData);
    }

    function renderRequirements(reqs) {
      if (!reqs || Object.keys(reqs).length === 0) return '<div class="panel-empty">Requirements have not been extracted yet.</div>';
      if (rawJsonTabs.requirements) {
        return `<div class="doc-stack"><div class="doc-toolbar"><button type="button" class="mini-btn" onclick="toggleRawJson('requirements')">Formatted view</button></div><div class="code-shell"><div class="eda-scroll">${escapeHtml(JSON.stringify(reqs, null, 2))}</div></div></div>`;
      }
      const clk = reqs.clocking ? `${reqs.clocking.clock_name || 'clk'} (${reqs.clocking.edge || 'posedge'})` : 'Combinational';
      const rstStr = Array.isArray(reqs.resets) && reqs.resets.length ? reqs.resets.map(r => `${r.signal_name} (${r.type}, active ${r.active_level})`).join(', ') : 'None';
      const portsRows = (reqs.ports || []).map(p => `<tr><td class="mono-cell">${escapeHtml(p.name)}</td><td>${escapeHtml(p.direction)}</td><td class="mono-cell">${escapeHtml(p.width_bits)} bit</td><td>${escapeHtml(p.description)}</td></tr>`).join('');
      const funcs = (reqs.functional_requirements || []).map(f => `<li>${escapeHtml(f)}</li>`).join('');
      const corners = (reqs.corner_cases || []).map(c => `<li>${escapeHtml(c)}</li>`).join('');
      window._artifactStore['tab_requirements'] = { filename: `${reqs.module_name || 'requirements'}.json`, content: JSON.stringify(reqs, null, 2) };
      return `
        <div class="doc-stack">
          <div class="doc-toolbar" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
            <button type="button" class="mini-btn" onclick="toggleRawJson('requirements')">Raw JSON</button>
            <button type="button" class="mini-btn" onclick="copyArtifact('tab_requirements', this)">Copy</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_requirements', 'md')">.md</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_requirements', 'doc')">.doc</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_requirements', 'pdf')">.pdf</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_requirements', 'txt')">.txt</button>
          </div>
          <div>
            <h3 class="doc-heading">${escapeHtml(reqs.module_name || 'Module')}</h3>
            <p class="doc-prose">${escapeHtml(reqs.summary || '')}</p>
          </div>
          <div class="kv-grid">
            <div class="kv-item"><div class="kv-label">Clocking</div><div class="kv-val mono-cell">${escapeHtml(clk)}</div></div>
            <div class="kv-item"><div class="kv-label">Resets</div><div class="kv-val">${escapeHtml(rstStr)}</div></div>
          </div>
          ${portsRows ? `<div><div class="doc-subheading">Port interface</div><div class="data-table-wrap"><table class="data-table"><thead><tr><th>Port</th><th>Direction</th><th>Width</th><th>Description</th></tr></thead><tbody>${portsRows}</tbody></table></div></div>` : ''}
          ${funcs ? `<div><div class="doc-subheading">Functional requirements</div><ul class="doc-list">${funcs}</ul></div>` : ''}
          ${corners ? `<div><div class="doc-subheading">Corner cases</div><ul class="doc-list">${corners}</ul></div>` : ''}
        </div>
      `;
    }

    function renderArchitecture(arch) {
      if (!arch || Object.keys(arch).length === 0) return '<div class="panel-empty">Microarchitecture plan has not been generated yet.</div>';
      if (rawJsonTabs.architecture) {
        return `<div class="doc-stack"><div class="doc-toolbar"><button type="button" class="mini-btn" onclick="toggleRawJson('architecture')">Formatted view</button></div><div class="code-shell"><div class="eda-scroll">${escapeHtml(JSON.stringify(arch, null, 2))}</div></div></div>`;
      }
      const regs = (arch.internal_registers || []).map(r => `<tr><td class="mono-cell">${escapeHtml(r.name)}</td><td class="mono-cell">${escapeHtml(r.width_bits)} bit</td><td class="mono-cell">${escapeHtml(r.reset_value)}</td><td>${escapeHtml(r.description)}</td></tr>`).join('');
      const sigs = (arch.internal_signals || []).map(s => `<tr><td class="mono-cell">${escapeHtml(s.name)}</td><td>${escapeHtml(s.type)}</td><td class="mono-cell">${escapeHtml(s.width_bits)} bit</td><td>${escapeHtml(s.description)}</td></tr>`).join('');
      const fsms = (arch.fsm_states || []).map(f => `<tr><td class="mono-cell">${escapeHtml(f.state_name)}</td><td class="mono-cell">${escapeHtml(f.encoding || 'auto')}</td><td>${escapeHtml((f.actions || []).join('; '))}</td></tr>`).join('');
      const ctrl = (arch.control_logic || []).map(c => `<li>${escapeHtml(c)}</li>`).join('');
      window._artifactStore['tab_architecture'] = { filename: `${arch.module_name || 'architecture'}.json`, content: JSON.stringify(arch, null, 2) };
      return `
        <div class="doc-stack">
          <div class="doc-toolbar" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
            <button type="button" class="mini-btn" onclick="toggleRawJson('architecture')">Raw JSON</button>
            <button type="button" class="mini-btn" onclick="copyArtifact('tab_architecture', this)">Copy</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_architecture', 'md')">.md</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_architecture', 'doc')">.doc</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_architecture', 'pdf')">.pdf</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_architecture', 'txt')">.txt</button>
          </div>
          <div>
            <h3 class="doc-heading">${escapeHtml(arch.module_name || 'Architecture')}</h3>
            <p class="doc-prose">${escapeHtml(arch.architecture_overview || '')}</p>
          </div>
          ${regs ? `<div><div class="doc-subheading">Internal registers</div><div class="data-table-wrap"><table class="data-table"><thead><tr><th>Register</th><th>Width</th><th>Reset</th><th>Description</th></tr></thead><tbody>${regs}</tbody></table></div></div>` : ''}
          ${sigs ? `<div><div class="doc-subheading">Internal signals</div><div class="data-table-wrap"><table class="data-table"><thead><tr><th>Signal</th><th>Type</th><th>Width</th><th>Description</th></tr></thead><tbody>${sigs}</tbody></table></div></div>` : ''}
          ${fsms ? `<div><div class="doc-subheading">FSM states</div><div class="data-table-wrap"><table class="data-table"><thead><tr><th>State</th><th>Encoding</th><th>Actions</th></tr></thead><tbody>${fsms}</tbody></table></div></div>` : ''}
          ${ctrl ? `<div><div class="doc-subheading">Control logic</div><ul class="doc-list">${ctrl}</ul></div>` : ''}
        </div>
      `;
    }

    function renderReview(rev) {
      if (!rev || Object.keys(rev).length === 0) return '<div class="panel-empty">Verification review has not completed yet.</div>';
      if (rawJsonTabs.review) {
        return `<div class="doc-stack"><div class="doc-toolbar"><button type="button" class="mini-btn" onclick="toggleRawJson('review')">Formatted view</button></div><div class="code-shell"><div class="eda-scroll">${escapeHtml(JSON.stringify(rev, null, 2))}</div></div></div>`;
      }
      const isPass = rev.status === 'PASS';
      const checks = [
        ['Lint', rev.lint_clean],
        ['Compile', rev.compilation_clean],
        ['Simulation', rev.simulation_clean],
        ['Synthesis', rev.synthesis_clean]
      ].map(([label, ok]) => `<span class="check-badge ${ok ? 'pass' : 'fail'}">${escapeHtml(label)}: ${ok ? 'Pass' : 'Fail'}</span>`).join('');
      const defects = (rev.defects || []).map(d => `<tr><td>${escapeHtml(d.severity)}</td><td>${escapeHtml(d.category)}</td><td class="mono-cell">${escapeHtml(d.file || '—')}${d.line ? ':' + escapeHtml(d.line) : ''}</td><td>${escapeHtml(d.message)}</td></tr>`).join('');
      window._artifactStore['tab_review'] = { filename: 'review.json', content: JSON.stringify(rev, null, 2) };
      return `
        <div class="doc-stack">
          <div class="doc-toolbar" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
            <button type="button" class="mini-btn" onclick="toggleRawJson('review')">Raw JSON</button>
            <button type="button" class="mini-btn" onclick="copyArtifact('tab_review', this)">Copy</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_review', 'md')">.md</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_review', 'doc')">.doc</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_review', 'pdf')">.pdf</button>
            <button type="button" class="mini-btn" onclick="downloadArtifactFmt('tab_review', 'txt')">.txt</button>
          </div>
          <div class="verdict-banner ${isPass ? 'pass' : 'fail'}">
            <div>
              <div class="verdict-title">${isPass ? 'PASS — Verification clean' : 'FAIL — Defects detected'}</div>
              <div class="verdict-sub">${escapeHtml(rev.summary || '')}</div>
            </div>
          </div>
          <div class="checks-list">${checks}</div>
          ${defects ? `<div><div class="doc-subheading">Defects</div><div class="data-table-wrap"><table class="data-table"><thead><tr><th>Severity</th><th>Category</th><th>Location</th><th>Message</th></tr></thead><tbody>${defects}</tbody></table></div></div>` : ''}
        </div>
      `;
    }

    function renderResultsTabs(data) {
      const art = data.artifacts || {};
      const modName = (art.requirements && art.requirements.module_name) || (art.architecture && art.architecture.module_name) || 'design';

      document.getElementById('panel-rtl').innerHTML = renderCodeViewer(art.rtl, `${modName}.v`, 'Synthesized RTL is not available yet.');
      document.getElementById('panel-testbench').innerHTML = renderCodeViewer(art.testbench, `tb_${modName}.v`, 'Verification testbench is not available yet.');

      const edaRes = renderEdaLogs(art.eda_reports);
      document.getElementById('panel-eda').innerHTML = edaRes.html;
      const edaBadge = document.getElementById('badge-tab-eda');
      if (edaRes.errCount > 0) {
        edaBadge.hidden = false;
        edaBadge.className = 'tab-badge error';
        edaBadge.innerText = `${edaRes.errCount} err`;
      } else if (edaRes.warnCount > 0) {
        edaBadge.hidden = false;
        edaBadge.className = 'tab-badge warn';
        edaBadge.innerText = `${edaRes.warnCount} warn`;
      } else {
        edaBadge.hidden = true;
      }

      document.getElementById('panel-architecture').innerHTML = renderArchitecture(art.architecture);
      document.getElementById('panel-requirements').innerHTML = renderRequirements(art.requirements);
      document.getElementById('panel-review').innerHTML = renderReview(art.review);

      const revBadge = document.getElementById('badge-tab-review');
      if (art.review && art.review.status === 'FAIL') {
        const cnt = (art.review.defects || []).length || 1;
        revBadge.hidden = false;
        revBadge.className = 'tab-badge error';
        revBadge.innerText = `${cnt}`;
      } else {
        revBadge.hidden = true;
      }
    }

    function jumpToAgentOutput(stageKey) {
      const def = AGENT_DEFS.find(d => d.key === stageKey);
      if (!def) return;
      if (def.tab === 'steps') {
        const btn = document.getElementById('steps-toggle');
        const body = document.getElementById('steps-body');
        btn.setAttribute('aria-expanded', 'true');
        body.hidden = false;
        if (activeRunData) renderLogsAccordion(activeRunData.logs || [], def.logNames);
        body.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      } else {
        switchTab(def.tab);
        document.getElementById(`panel-${def.tab}`).scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
      closeMobileDrawers();
    }

    function renderInspector(data, totalSec = null, perAgent = {}) {
      const stepper = document.getElementById('inspector-stepper');
      const repairBanner = document.getElementById('repair-banner');
      const stages = (data && data.stages) || {};
      const runStatus = data ? data.status : null;
      const iter = (data && data.iteration) || 0;

      if (data && iter > 0) {
        repairBanner.hidden = false;
        const activeAgent = data.active_agent || 'target agent';
        repairBanner.innerText = `Repair attempt ${iter + 1} of 8 · Retrying ${activeAgent}`;
      } else {
        repairBanner.hidden = true;
      }

      const isTerminal = ['SUCCESS', 'COMPLETED', 'HUMAN_ESCALATION', 'FAILED', 'CANCELLED'].includes(runStatus);

      stepper.innerHTML = AGENT_DEFS.map(def => {
        const st = stages[def.key] || {};
        let raw = st.status || 'WAITING';
        if (isTerminal && raw === 'WAITING') raw = 'SKIPPED';

        let cls = '';
        let label = 'Pending';
        let dotCls = 'dot';
        if (raw === 'RUNNING') { cls = 'running'; label = iter > 0 && data.current_state === def.key ? 'Retrying' : 'Running'; dotCls = 'dot running'; }
        else if (raw === 'DONE') { cls = 'done'; label = 'Done'; dotCls = 'dot pass'; }
        else if (raw === 'FAILED') { cls = 'failed'; label = 'Failed'; dotCls = 'dot fail'; }
        else if (raw === 'SKIPPED') { cls = ''; label = 'Skipped'; dotCls = 'dot'; }

        const durText = (perAgent[def.key] !== undefined && raw !== 'RUNNING' && raw !== 'WAITING') ? `${perAgent[def.key]}s` : '';

        return `
          <button type="button" class="step-btn ${cls}" id="insp-${def.key}" onclick="jumpToAgentOutput('${def.key}')">
            <div class="step-top">
              <span class="step-name">${escapeHtml(def.name)}</span>
              <span class="step-right-meta">
                ${durText ? `<span class="step-dur">${escapeHtml(durText)}</span>` : ''}
                <span class="step-status ${cls}">
                  <span class="${dotCls}" aria-hidden="true"></span>
                  <span>${escapeHtml(label)}</span>
                </span>
              </span>
            </div>
            <div class="step-role">${escapeHtml(st.detail || def.role)}</div>
          </button>
        `;
      }).join('');

      if (data && data.current_state && data.current_state !== lastActiveStage) {
        lastActiveStage = data.current_state;
        const activeEl = document.getElementById(`insp-${data.current_state}`);
        if (activeEl) activeEl.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }

      // Summary Block
      const art = (data && data.artifacts) || {};
      const rev = art.review;
      document.getElementById('sum-verdict').innerText = rev && rev.status ? rev.status : (data ? data.status : '—');
      document.getElementById('sum-time').innerText = totalSec !== null ? `${totalSec}s` : '—';

      const checksEl = document.getElementById('sum-checks');
      if (rev && rev.status) {
        checksEl.innerHTML = [
          ['Lint', rev.lint_clean],
          ['Compile', rev.compilation_clean],
          ['Sim', rev.simulation_clean],
          ['Synth', rev.synthesis_clean]
        ].map(([lbl, ok]) => `<span class="check-badge ${ok ? 'pass' : 'fail'}">${lbl}: ${ok ? 'Pass' : 'Fail'}</span>`).join('');
      } else {
        checksEl.innerHTML = '';
      }

      // Files Block
      const modName = (art.requirements && art.requirements.module_name) || (art.architecture && art.architecture.module_name) || 'design';
      const files = [];
      if (art.rtl) files.push({ name: `${modName}.v`, tab: 'rtl', content: art.rtl });
      if (art.testbench) files.push({ name: `tb_${modName}.v`, tab: 'testbench', content: art.testbench });
      if (art.eda_reports) files.push({ name: 'eda_reports.log', tab: 'eda', content: art.eda_reports });
      if (art.architecture && Object.keys(art.architecture).length) files.push({ name: 'architecture.json', tab: 'architecture', content: JSON.stringify(art.architecture, null, 2) });
      if (art.requirements && Object.keys(art.requirements).length) files.push({ name: 'requirements.json', tab: 'requirements', content: JSON.stringify(art.requirements, null, 2) });
      if (art.review && Object.keys(art.review).length) files.push({ name: 'review.json', tab: 'review', content: JSON.stringify(art.review, null, 2) });

      const filesEl = document.getElementById('files-list');
      const filesCountEl = document.getElementById('files-count');
      if (filesCountEl) filesCountEl.innerText = String(files.length);
      if (files.length === 0) {
        filesEl.innerHTML = '<div style="font-size:13px;color:var(--text-secondary);padding:6px 0;">No artifacts generated yet.</div>';
      } else {
        filesEl.innerHTML = files.map((f, idx) => {
          const key = `file_${idx}`;
          window._artifactStore[key] = { filename: f.name, content: f.content };
          return `
            <div class="file-row">
              <span class="file-name">${escapeHtml(f.name)}</span>
              <div class="file-actions">
                <button type="button" class="mini-btn" onclick="switchTab('${f.tab}'); closeMobileDrawers();">Open</button>
                <button type="button" class="mini-btn" onclick="copyArtifact('${key}', this)">Copy</button>
                <button type="button" class="mini-btn" onclick="downloadArtifact('${key}')">Download</button>
              </div>
            </div>
          `;
        }).join('');
      }
    }

    async function openWaveforms() {
      if (!activeRunId) {
        showError('Select or execute a run before opening waveforms.');
        return;
      }
      clearError();
      try {
        const res = await fetch(`/api/runs/${activeRunId}/wave`, { method: 'POST' });
        const data = await res.json();
        if (data.status !== 'launched') {
          showError('No .vcd waveform file was found for this run yet.');
        }
      } catch (e) {
        showError('Unable to launch GTKWave: ' + e.message, openWaveforms);
      }
    }

    initSystem();
  </script>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse)
def serve_dashboard():
    """Serves the main interactive dashboard interface."""
    return HTMLResponse(
        content=DASHBOARD_HTML,
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
    )


@router.get("/rtlModulesCatalog.js", include_in_schema=False)
def serve_modules_catalog():
    """Serves the 50-module 7-category RTL catalog."""
    catalog_path = Path(__file__).resolve().parent / "rtlModulesCatalog.js"
    if not catalog_path.exists():
        raise HTTPException(status_code=404, detail="RTL modules catalog not found")
    return FileResponse(
        catalog_path,
        media_type="application/javascript",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
    )


@router.get("/logo.png", include_in_schema=False)
def serve_logo():
    """Serves the RTL labs. brand logo."""
    logo_path = Path(__file__).resolve().parent / "logo.png"
    if not logo_path.exists():
        raise HTTPException(status_code=404, detail="Logo not found")
    return FileResponse(logo_path, media_type="image/png")


@router.get("/asterisk-mark.png", include_in_schema=False)
def serve_asterisk_mark():
    """Serves the spinning RTL Coder asterisk avatar."""
    logo_path = Path(__file__).resolve().parent / "asterisk_mark.png"
    if not logo_path.exists():
        raise HTTPException(status_code=404, detail="Asterisk mark not found")
    return FileResponse(logo_path, media_type="image/png")


@router.get("/iit-dwd-logo.png", include_in_schema=False)
def serve_iit_dwd_logo():
    """Serves the IIT Dharwad logo."""
    logo_path = Path(__file__).resolve().parent / "iit_dwd_logo.png"
    if not logo_path.exists():
        raise HTTPException(status_code=404, detail="IIT DWD logo not found")
    return FileResponse(logo_path, media_type="image/png")


@router.get("/favicon.ico", include_in_schema=False)
def serve_favicon():
    """Serves the RTL labs. favicon."""
    logo_path = Path(__file__).resolve().parent / "logo.png"
    if not logo_path.exists():
        raise HTTPException(status_code=404, detail="Favicon not found")
    return FileResponse(logo_path, media_type="image/png")


@router.get("/api/presets")
def get_presets() -> Dict[str, str]:
    """Loads full hardware specification presets from designs/*/spec.txt."""
    designs_dir = config.base_dir / "designs"
    presets: Dict[str, str] = {}
    if designs_dir.exists():
        for spec_file in sorted(designs_dir.glob("*/spec.txt")):
            presets[spec_file.parent.name] = spec_file.read_text(encoding="utf-8").strip()
    return presets


@router.get("/api/system/status")
def system_status() -> Dict[str, Any]:
    """Audits local LLM and WSL EDA availability."""
    ollama = OllamaClient()
    ok, models = ollama.check_health()
    return {
        "ollama_online": ok,
        "cloud_mode": bool(config.gemini_api_key),
        "gemini_model": config.gemini_model,
        "primary_model": config.primary_model,
        "fast_model": config.fast_model,
        "installed_models": models,
        "wsl_ready": True,
    }


def _extract_short_run_name(spec_text: str) -> str:
    """Extracts a short, clean module/design slug from a hardware specification."""
    if not spec_text:
        return "rtl_design"
    patterns = [
        r"Module\s+Name\s*:\s*([a-zA-Z_][a-zA-Z0-9_]*)",
        r"named\s+`?([a-zA-Z_][a-zA-Z0-9_]*)`?",
        r"\bmodule\s+`?([a-zA-Z_][a-zA-Z0-9_]*)`?",
    ]
    for pat in patterns:
        m = re.search(pat, spec_text, flags=re.IGNORECASE)
        if m:
            slug = re.sub(r"[^a-zA-Z0-9_]+", "_", m.group(1)).strip("_").lower()
            if slug and slug not in {"named", "module", "verilog"}:
                return slug[:28]

    first_line = next((ln.strip() for ln in spec_text.splitlines() if ln.strip()), "rtl_design")
    words = [w.lower() for w in re.findall(r"[a-zA-Z0-9]+", first_line) if w.lower() not in {"design", "a", "an", "the", "synthesizable", "verilog", "2001", "module", "with", "for", "write", "create"}]
    slug = "_".join(words[:3]) if words else "rtl_design"
    return slug[:28] or "rtl_design"


def _resolve_run_display_name(run_dir: Path, live_data: Dict[str, Any] = None) -> str:
    """Resolves a short, specific display name for a run (avoiding raw web_YYYYMMDD_HHMMSS)."""
    if live_data and live_data.get("display_name"):
        return str(live_data["display_name"])

    for fname in ("requirements.json", "architecture.json"):
        fp = run_dir / fname
        if fp.exists():
            try:
                obj = json.loads(fp.read_text(encoding="utf-8"))
                if obj.get("module_name"):
                    return str(obj["module_name"])[:28]
            except Exception:
                pass

    rtl_files = list((run_dir / "rtl").glob("*.v")) if (run_dir / "rtl").exists() else []
    if rtl_files:
        return rtl_files[0].stem[:28]

    if live_data:
        art = live_data.get("artifacts", {}) or {}
        for key in ("requirements", "architecture"):
            if isinstance(art.get(key), dict) and art[key].get("module_name"):
                return str(art[key]["module_name"])[:28]
        if art.get("spec_text"):
            return _extract_short_run_name(art["spec_text"])

    spec_file = run_dir / "spec" / "spec.txt"
    if spec_file.exists():
        try:
            return _extract_short_run_name(spec_file.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            pass

    if run_dir.name.startswith("web_"):
        return f"run_{run_dir.name[-6:]}"
    return run_dir.name


@router.get("/api/runs")
def list_runs() -> List[Dict[str, Any]]:
    """Lists past execution runs with short, specific names."""
    runs_dir = config.base_dir / "runs"
    if not runs_dir.exists():
        return []

    results = []
    for d in sorted(runs_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if d.is_dir() and d.name != "history":
            review_files = list((d / "reports").glob("review_iter_*.json")) if (d / "reports").exists() else []
            live_data = None
            if (d / "live_status.json").exists():
                try:
                    live_data = json.loads((d / "live_status.json").read_text(encoding="utf-8"))
                except Exception:
                    live_data = None

            status = "UNKNOWN"
            if review_files:
                try:
                    rev_data = json.loads(sorted(review_files)[-1].read_text(encoding="utf-8"))
                    status = rev_data.get("status", "UNKNOWN")
                except Exception:
                    pass
            elif live_data:
                status = live_data.get("status", "RUNNING")

            results.append({
                "run_id": d.name,
                "display_name": _resolve_run_display_name(d, live_data=live_data),
                "mtime": d.stat().st_mtime,
                "status": status,
            })
    return results


def _safe_run_dir(run_id: str) -> Path:
    """Validates run_id against path traversal and resolves it inside runs/."""
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", run_id or ""):
        raise HTTPException(status_code=400, detail="Invalid run_id")
    runs_base = (config.base_dir / "runs").resolve()
    target = (runs_base / run_id).resolve()
    if not target.is_relative_to(runs_base):
        raise HTTPException(status_code=400, detail="Invalid run_id path")
    return target


def _require_local_client(request: Request) -> None:
    """Blocks destructive/host-GUI endpoints when accessed through a public proxy or tunnel."""
    if request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for"):
        raise HTTPException(status_code=403, detail="Action restricted to localhost")
    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1", "localhost", "testclient"):
        raise HTTPException(status_code=403, detail="Action restricted to localhost")


@router.get("/api/runs/{run_id}")
def get_run(run_id: str) -> Dict[str, Any]:
    """Retrieves full collateral, code, and reports for a given run."""
    run_dir = _safe_run_dir(run_id)
    if not run_dir.exists():
        raise HTTPException(status_code=404, detail="Run not found")

    rtl_code = ""
    rtl_files = list((run_dir / "rtl").glob("*.v")) if (run_dir / "rtl").exists() else []
    if rtl_files:
        rtl_code = rtl_files[0].read_text(encoding="utf-8")

    tb_code = ""
    tb_files = list((run_dir / "verification").glob("*.v")) if (run_dir / "verification").exists() else []
    if tb_files:
        tb_code = tb_files[0].read_text(encoding="utf-8")

    reqs = {}
    req_file = run_dir / "requirements.json"
    if req_file.exists():
        reqs = json.loads(req_file.read_text(encoding="utf-8"))

    arch = {}
    arch_file = run_dir / "architecture.json"
    if arch_file.exists():
        arch = json.loads(arch_file.read_text(encoding="utf-8"))

    review = {}
    rev_files = list((run_dir / "reports").glob("review_iter_*.json")) if (run_dir / "reports").exists() else []
    if rev_files:
        review = json.loads(sorted(rev_files)[-1].read_text(encoding="utf-8"))

    eda_logs = []
    if (run_dir / "reports").exists():
        for log in sorted((run_dir / "reports").glob("*.log")):
            eda_logs.append(f"=== {log.name} ===\n" + log.read_text(encoding="utf-8", errors="replace"))

    return {
        "run_id": run_id,
        "rtl": rtl_code,
        "testbench": tb_code,
        "requirements": reqs,
        "architecture": arch,
        "review": review,
        "eda_reports": "\n\n".join(eda_logs),
    }


@router.get("/api/runs/{run_id}/live")
def get_run_live(run_id: str) -> Dict[str, Any]:
    """Retrieves real-time status and live generated collateral for visualization."""
    run_dir = _safe_run_dir(run_id)
    if not run_dir.exists():
        raise HTTPException(status_code=404, detail="Run not found")

    status_file = run_dir / "live_status.json"
    if status_file.exists():
        try:
            data = json.loads(status_file.read_text(encoding="utf-8"))
            artifacts = data.setdefault("artifacts", {})
            if not artifacts.get("rtl"):
                rtl_files = list((run_dir / "rtl").glob("*.v")) if (run_dir / "rtl").exists() else []
                if rtl_files:
                    artifacts["rtl"] = rtl_files[0].read_text(encoding="utf-8")
            if not artifacts.get("testbench"):
                tb_files = list((run_dir / "verification").glob("*.v")) if (run_dir / "verification").exists() else []
                if tb_files:
                    artifacts["testbench"] = tb_files[0].read_text(encoding="utf-8")
            if not artifacts.get("requirements"):
                req_file = run_dir / "requirements.json"
                if req_file.exists():
                    artifacts["requirements"] = json.loads(req_file.read_text(encoding="utf-8"))
            if not artifacts.get("architecture"):
                arch_file = run_dir / "architecture.json"
                if arch_file.exists():
                    artifacts["architecture"] = json.loads(arch_file.read_text(encoding="utf-8"))
            if not artifacts.get("review"):
                rev_files = list((run_dir / "reports").glob("review_iter_*.json")) if (run_dir / "reports").exists() else []
                if rev_files:
                    artifacts["review"] = json.loads(sorted(rev_files)[-1].read_text(encoding="utf-8"))
            if not artifacts.get("eda_reports"):
                if (run_dir / "reports").exists():
                    logs = []
                    for lf in sorted((run_dir / "reports").glob("*.log")):
                        logs.append(f"=== {lf.name} ===\n" + lf.read_text(encoding="utf-8", errors="replace"))
                    if logs:
                        artifacts["eda_reports"] = "\n\n".join(logs)
            if not data.get("display_name"):
                data["display_name"] = _resolve_run_display_name(run_dir, live_data=data)
            return data
        except Exception:
            pass

    # Fallback to get_run
    run_data = get_run(run_id)
    return {
        "run_id": run_id,
        "display_name": _resolve_run_display_name(run_dir),
        "status": "COMPLETED",
        "current_state": "SUCCESS" if run_data.get("review", {}).get("status") == "PASS" else "COMPLETED",
        "active_agent": "None",
        "agent_role_desc": "Execution finished",
        "progress_percent": 100,
        "stages": {},
        "logs": [],
        "artifacts": {
            "rtl": run_data.get("rtl"),
            "testbench": run_data.get("testbench"),
            "requirements": run_data.get("requirements"),
            "architecture": run_data.get("architecture"),
            "review": run_data.get("review"),
            "eda_reports": run_data.get("eda_reports"),
        }
    }


class RunRequest(BaseModel):
    spec_text: str
    mode: str = "flash"


_active_cancel_events: Dict[str, threading.Event] = {}
_active_cancel_lock = threading.Lock()


def _abort_all_running_jobs(reason: str = "Stopped when dashboard restarted.") -> int:
    """Signals any active worker threads to stop and clears stale RUNNING states on disk."""
    stopped = 0
    with _active_cancel_lock:
        for ev in _active_cancel_events.values():
            ev.set()
            stopped += 1

    runs_dir = config.base_dir / "runs"
    if runs_dir.exists():
        for st_file in runs_dir.glob("*/live_status.json"):
            try:
                data = json.loads(st_file.read_text(encoding="utf-8"))
                if str(data.get("status", "")).upper() == "RUNNING":
                    data["status"] = "CANCELLED"
                    data["current_state"] = "FAILED"
                    data["active_agent"] = "System"
                    data["agent_role_desc"] = reason
                    logs = data.setdefault("logs", [])
                    logs.append({
                        "time": datetime.now().strftime("%H:%M:%S"),
                        "agent": "System",
                        "message": reason,
                    })
                    st_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
                    stopped += 1
            except Exception:
                pass
    return stopped


@router.on_event("startup")
def _cleanup_stale_runs_on_startup():
    """Ensures stale RUNNING tasks never resume or choke the pipeline after a restart."""
    _abort_all_running_jobs("Stopped previous request on dashboard startup.")


def _run_pipeline_worker(run_id: str, spec_text: str, mode: str = "flash", cancel_event: threading.Event = None):
    """Executes the closed-loop pipeline asynchronously in a background thread."""
    from agents import (
        ArchitectAgent,
        ReflectionAgent,
        ReviewerAgent,
        RTLCoderAgent,
        ScriptEngineerAgent,
        SpecificationAnalystAgent,
        VerificationEngineerAgent,
    )
    from gateway.gateway_client import InferenceGatewayClient
    from orchestrator import Orchestrator, PipelineContext, RealEDAExecutor
    from schemas import create_run_layout

    def _on_progress(_status_data):
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("Execution cancelled by dashboard restart.")

    try:
        run_paths = create_run_layout(run_id=run_id, base_dir=config.base_dir / "runs")
        ctx = PipelineContext(
            run_id=run_id,
            run_paths=run_paths,
            spec_text=spec_text,
            max_iterations=8,
        )

        client = InferenceGatewayClient(in_process=True)
        mode_norm = (mode or "flash").lower()
        is_flash = mode_norm in ("flash", "fast", "1.5b")
        if is_flash:
            # RTL FLASH: strictly 1.5B across every LLM agent (zero model swaps, fast execution)
            aux_model = config.fast_model
            coder_model = config.fast_model
        elif mode_norm in ("ultra", "balanced"):
            # RTL ULTRA: Balanced 3B coder/verif + 1.5B auxiliary agents
            aux_model = config.fast_model
            coder_model = config.primary_model
        else:
            # RTL MAX: 3B across every LLM agent
            aux_model = config.primary_model
            coder_model = config.primary_model

        spec_agent = SpecificationAnalystAgent(gateway_client=client, model=aux_model, temperature=0.0)
        arch_agent = ArchitectAgent(gateway_client=client, model=aux_model, temperature=0.0)
        rtl_agent = RTLCoderAgent(
            gateway_client=client,
            model=coder_model,
            temperature=0.0,
            allow_model_escalation=not is_flash,
        )
        verif_agent = VerificationEngineerAgent(gateway_client=client, model=coder_model, temperature=0.0)
        script_agent = ScriptEngineerAgent(gateway_client=client, model=aux_model, temperature=0.0)
        eda_executor = RealEDAExecutor()
        reviewer_agent = ReviewerAgent(gateway_client=client, model=aux_model)
        reflection_agent = ReflectionAgent(gateway_client=client, model=aux_model)

        orchestrator = Orchestrator(
            spec_agent=spec_agent,
            arch_agent=arch_agent,
            rtl_agent=rtl_agent,
            verif_agent=verif_agent,
            script_agent=script_agent,
            eda_executor=eda_executor,
            reviewer_agent=reviewer_agent,
            reflection_agent=reflection_agent,
            enable_git_commits=False,
            progress_callback=_on_progress,
        )

        orchestrator.run(ctx)
    except InterruptedError as ex:
        status_file = config.base_dir / "runs" / run_id / "live_status.json"
        try:
            status_data = json.loads(status_file.read_text(encoding="utf-8")) if status_file.exists() else {}
        except Exception:
            status_data = {}
        status_data["status"] = "CANCELLED"
        status_data["agent_role_desc"] = str(ex)
        logs = status_data.setdefault("logs", [])
        logs.append({
            "time": datetime.now().strftime("%H:%M:%S"),
            "agent": "System",
            "message": str(ex),
        })
        try:
            status_file.write_text(json.dumps(status_data, indent=2), encoding="utf-8")
        except Exception:
            pass
    except Exception as ex:
        status_file = config.base_dir / "runs" / run_id / "live_status.json"
        try:
            status_data = json.loads(status_file.read_text(encoding="utf-8")) if status_file.exists() else {}
        except Exception:
            status_data = {}
        status_data["status"] = "FAILED"
        logs = status_data.setdefault("logs", [])
        logs.append({
            "time": datetime.now().strftime("%H:%M:%S"),
            "agent": "System",
            "message": f"Execution error: {str(ex)}",
        })
        try:
            status_file.write_text(json.dumps(status_data, indent=2), encoding="utf-8")
        except Exception:
            pass
    finally:
        with _active_cancel_lock:
            _active_cancel_events.pop(run_id, None)


def _classify_conversational_query(spec_text: str) -> str:
    """Returns 'guide', 'qa', or 'pipeline' so greetings/questions never stall the RTL synthesis pipeline."""
    text = (spec_text or "").strip().lower()
    if not text:
        return "guide"

    hardware_build_kw = (
        "module ", "verilog", "rtl", "port", "clk", "clock", "rst", "reset",
        "counter", "fifo", "uart", "spi", "i2c", "alu", "fsm", "mux", "demux",
        "arbiter", "multiplier", "divider", "shift", "crc", "lfsr", "dma", "axi",
        "apb", "pwm", "timer", "watchdog", "debouncer", "stretcher", "ram", "lifo",
        "encoder", "decoder", "synthesizable", "always @", "input ", "output ",
    )
    has_hw_spec = any(k in text for k in hardware_build_kw)
    build_verbs = ("design ", "build ", "create ", "generate ", "write ", "implement ", "synthesize ", "make ")
    has_build_intent = any(v in text for v in build_verbs)

    greeting_exact = {
        "hi", "hii", "hello", "hey", "yo", "hola", "good morning", "good afternoon",
        "good evening", "help", "?", "thanks", "thank you", "ok", "okay", "test",
    }
    meta_phrases = (
        "who are you", "what are you", "what is this", "what can you do",
        "what are you built for", "how does this work", "how do i use", "how to use",
        "what do you do", "introduce yourself", "guide me",
    )
    if text.rstrip("!?., ") in greeting_exact or any(p in text for p in meta_phrases):
        return "guide"

    words = re.findall(r"[a-zA-Z0-9_]+", text)
    if not has_hw_spec and (len(words) <= 5 or text.endswith("?")) and not has_build_intent:
        return "qa"

    if not has_hw_spec and not has_build_intent and len(words) < 8:
        return "guide"

    return "pipeline"


def _build_chat_guide_payload(spec_text: str, kind: str) -> Dict[str, Any]:
    """Builds a clear assistant guidance response explaining what RTL labs. is built for."""
    answer = None
    if kind == "qa":
        try:
            client = OllamaClient()
            ok, _ = client.check_health()
            if ok:
                answer = client.generate(
                    model=config.fast_model,
                    prompt=(
                        f"You are RTL labs. Assistant (powered by IIT Dharwad), built specifically for Verilog-2001 RTL design, "
                        f"testbench verification, and WSL2 EDA flows (Verilator, Icarus Verilog, Yosys). "
                        f"Briefly and helpfully answer this user question in 3-5 sentences, and if it is unrelated to hardware/RTL, "
                        f"gently remind them what RTL labs. is built for:\n\nUser: {spec_text}"
                    ),
                ).strip()
        except Exception:
            answer = None

    return {
        "type": "chat",
        "title": "RTL labs. Workbench Guide",
        "intro": (
            "I am RTL labs., an automated Verilog-2001 hardware synthesis and EDA verification workbench "
            "(powered by IIT Dharwad & Qwen2.5-Coder 1.5B/3B). I am built specifically to design digital hardware modules, "
            "generate self-checking testbenches, run real Verilator/Icarus/Yosys EDA checks in WSL2, and automatically repair defects."
        ),
        "answer": answer,
        "steps": [
            "Browse the 7 Hardware Categories (50 parameterized modules) on the home screen and customize widths, reset style, and clock edge.",
            "Or type a hardware specification describing the module name, ports, clocking, reset behavior, and logic.",
            "Click Execute to run the 8-stage pipeline (Spec Analyst -> Architect -> RTL Coder -> Verif Engineer -> Script Engineer -> EDA Engine -> Reviewer -> Reflection).",
            "Inspect Verilog RTL, testbench assertions, EDA logs, GTKWave waveforms, and export files in .v, .md, .doc, .pdf, or .txt."
        ],
        "examples": [
            {"label": "Try Up/Down Counter", "cat": "counters_timers", "mod": "up_down_counter"},
            {"label": "Try Synchronous FIFO", "cat": "fifos_memory", "mod": "sync_fifo"},
            {"label": "Try UART Transmitter", "cat": "serial_peripherals", "mod": "uart_tx"},
        ],
    }


@router.post("/api/runs")
def trigger_run(payload: RunRequest) -> Dict[str, Any]:
    """Dispatches either a conversational guide reply or the full multi-agent RTL pipeline."""
    if len(payload.spec_text or "") > 12000:
        raise HTTPException(status_code=413, detail="Specification exceeds 12,000 character limit")
    with _active_cancel_lock:
        if len(_active_cancel_events) >= 2:
            raise HTTPException(status_code=429, detail="Server busy: max concurrent synthesis runs reached")
    query_kind = _classify_conversational_query(payload.spec_text)
    if query_kind in ("guide", "qa"):
        return _build_chat_guide_payload(payload.spec_text, query_kind)

    base_slug = _extract_short_run_name(payload.spec_text)
    runs_base = config.base_dir / "runs"
    runs_base.mkdir(parents=True, exist_ok=True)

    run_id = base_slug
    idx = 2
    while (runs_base / run_id).exists():
        run_id = f"{base_slug}_{idx}"
        idx += 1

    run_dir = runs_base / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    is_flash = (payload.mode or "").lower() in ("flash", "fast", "1.5b")
    init_badge = "1.5B" if is_flash else "3B"
    coder_badge = "1.5B" if is_flash else "3B"
    aux_badge = "1.5B" if (is_flash or (payload.mode or "").lower() in ("ultra", "balanced")) else "3B"
    initial_status = {
        "run_id": run_id,
        "display_name": run_id,
        "status": "RUNNING",
        "current_state": "SPEC_ANALYSIS",
        "active_agent": "Specification Analyst",
        "agent_role_desc": "Parsing requirements schema and extracting ports...",
        "iteration": 0,
        "progress_percent": 8,
        "stages": {
            "SPEC_ANALYSIS": {"name": "Spec Analyst", "status": "RUNNING", "detail": f"Extracting ports & clocking with {aux_badge}", "badge": aux_badge},
            "ARCHITECTURE_DESIGN": {"name": "Architect", "status": "WAITING", "detail": "Pending microarchitecture planning", "badge": aux_badge},
            "RTL_GENERATION": {"name": "RTL Coder", "status": "WAITING", "detail": "Pending Verilog synthesis", "badge": coder_badge},
            "VERIFICATION_GENERATION": {"name": "Verif Engineer", "status": "WAITING", "detail": "Pending testbench generation", "badge": coder_badge},
            "SCRIPT_ENGINEER": {"name": "Script Engineer", "status": "WAITING", "detail": "Pending EDA script generation", "badge": "Auto"},
            "EDA_EXECUTION": {"name": "EDA Engine", "status": "WAITING", "detail": "Pending WSL2 execution", "badge": "WSL2"},
            "REVIEW": {"name": "Reviewer", "status": "WAITING", "detail": "Pending verification review", "badge": "Audit"},
            "REFLECTION": {"name": "Reflection", "status": "WAITING", "detail": "Pending diagnosis & repair", "badge": aux_badge},
        },
        "logs": [
            {"time": datetime.now().strftime("%H:%M:%S"), "agent": "System", "message": f"Run '{run_id}' registered. Closed-loop multi-agent flow dispatched."}
        ],
        "artifacts": {
            "spec_text": payload.spec_text,
            "requirements": None,
            "architecture": None,
            "rtl": None,
            "testbench": None,
            "eda_reports": None,
            "review": None,
        }
    }
    (run_dir / "live_status.json").write_text(json.dumps(initial_status, indent=2), encoding="utf-8")

    cancel_ev = threading.Event()
    with _active_cancel_lock:
        _active_cancel_events[run_id] = cancel_ev

    worker_thread = threading.Thread(
        target=_run_pipeline_worker,
        args=(run_id, payload.spec_text, payload.mode, cancel_ev),
        daemon=True,
    )
    worker_thread.start()

    return {"run_id": run_id, "display_name": run_id, "status": "started"}


def _force_remove_dir(path: Path) -> bool:
    """Removes a directory tree on Windows/OneDrive even when read-only attributes are set."""
    def _handle_err(func, p, _exc_info):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except Exception:
            pass

    try:
        for root, dirs, files in os.walk(path, topdown=False):
            for name in files:
                fp = os.path.join(root, name)
                try:
                    os.chmod(fp, stat.S_IWRITE)
                except Exception:
                    pass
            for name in dirs:
                dp = os.path.join(root, name)
                try:
                    os.chmod(dp, stat.S_IWRITE)
                except Exception:
                    pass
        shutil.rmtree(path, onerror=_handle_err)
    except Exception:
        pass

    if path.exists():
        try:
            subprocess.run(
                ["cmd", "/c", "rmdir", "/s", "/q", str(path)],
                check=False,
                capture_output=True,
                timeout=10,
            )
        except Exception:
            pass

    return not path.exists()


@router.delete("/api/runs")
def delete_all_runs(request: Request) -> Dict[str, Any]:
    """Stops active runs and deletes all past execution directories under runs/ (localhost only)."""
    _require_local_client(request)
    _abort_all_running_jobs("Stopped because all past executions were deleted.")
    runs_dir = config.base_dir / "runs"
    deleted = 0
    if runs_dir.exists():
        for d in list(runs_dir.iterdir()):
            if d.is_dir() and d.name != "history":
                if _force_remove_dir(d):
                    deleted += 1
    return {"deleted": deleted}


@router.post("/api/system/restart")
def restart_system(request: Request) -> Dict[str, Any]:
    """Stops all previous active/stale requests and resets backend for a fresh chat (localhost only)."""
    _require_local_client(request)
    stopped = _abort_all_running_jobs("Stopped by dashboard restart.")
    ollama = OllamaClient()
    ok, _ = ollama.check_health()
    return {"status": "restarted", "stopped_runs": stopped, "ollama_online": ok}


@router.post("/api/runs/{run_id}/wave")
def launch_wave(run_id: str, request: Request):
    """Triggers GTKWave for a given run (localhost only)."""
    _require_local_client(request)
    run_dir = _safe_run_dir(run_id)
    vcd_files = list((run_dir / "reports").glob("*.vcd")) + list((run_dir / "verification").glob("*.vcd"))
    if vcd_files:
        runner = WSLCommandRunner()
        wsl_vcd = runner.to_wsl_path(vcd_files[0])
        subprocess.Popen(["wsl", "--exec", "gtkwave", wsl_vcd])
        return {"status": "launched", "vcd": str(vcd_files[0])}
    return {"status": "no_vcd_found"}
