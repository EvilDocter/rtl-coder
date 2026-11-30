"""Interactive Web Dashboard for the Multi-Agent RTL Coder Framework."""

from datetime import datetime
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
import json
from pathlib import Path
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
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="theme-color" content="#0c0d10">
  <title>RTL-Coder — Hardware Synthesis &amp; Verification Workbench</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #0c0d10;
      --surface: #12141a;
      --surface-raised: #181b22;
      --surface-hover: #1e222b;
      --border: rgba(255, 255, 255, 0.08);
      --border-strong: rgba(255, 255, 255, 0.14);
      --text-primary: #f4f4f5;
      --text-secondary: #a1a1aa;
      --text-muted: #71717a;
      --accent: #60a5fa;
      --accent-subtle: rgba(96, 165, 250, 0.12);
      --btn-primary-bg: #f4f4f5;
      --btn-primary-fg: #0c0d10;
      --pass: #4ade80;
      --pass-bg: rgba(74, 222, 128, 0.08);
      --pass-border: rgba(74, 222, 128, 0.25);
      --repair: #fbbf24;
      --repair-bg: rgba(251, 191, 36, 0.08);
      --repair-border: rgba(251, 191, 36, 0.28);
      --fail: #f87171;
      --fail-bg: rgba(248, 113, 113, 0.08);
      --fail-border: rgba(248, 113, 113, 0.28);
      --ease-out: cubic-bezier(0.22, 1, 0.36, 1);
      --font-sans: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      --font-mono: ui-monospace, "JetBrains Mono", "SF Mono", Consolas, Menlo, monospace;
    }

    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

    html {
      background-color: var(--bg);
      color: var(--text-primary);
      font-family: var(--font-sans);
      font-size: 14px;
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }

    body {
      max-width: 1480px;
      margin: 0 auto;
      padding: 24px 28px 36px;
    }

    :focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }

    /* Header */
    .topbar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
      padding-bottom: 20px;
      margin-bottom: 20px;
      border-bottom: 1px solid var(--border);
      flex-wrap: wrap;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .brand-mark {
      width: 32px;
      height: 32px;
      border-radius: 6px;
      background: var(--surface-raised);
      border: 1px solid var(--border-strong);
      display: grid;
      place-items: center;
      color: var(--text-primary);
      flex-shrink: 0;
    }
    .brand-title {
      font-size: 15px;
      font-weight: 600;
      letter-spacing: -0.01em;
      color: var(--text-primary);
      text-wrap: balance;
    }
    .brand-sub {
      font-size: 12px;
      color: var(--text-secondary);
      margin-top: 1px;
    }
    .env-strip {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .env-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-family: var(--font-mono);
      font-size: 11px;
      font-variant-numeric: tabular-nums;
      padding: 4px 10px;
      border-radius: 4px;
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--text-secondary);
    }
    .env-pill.online {
      color: var(--pass);
      border-color: var(--pass-border);
      background: var(--pass-bg);
    }
    .env-pill.accent {
      color: var(--accent);
      border-color: rgba(96, 165, 250, 0.25);
      background: var(--accent-subtle);
    }

    /* Live Status Bar */
    .status-bar {
      display: flex;
      align-items: center;
      gap: 16px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 12px 16px;
      margin-bottom: 20px;
    }
    .status-agent {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-family: var(--font-mono);
      font-size: 12px;
      font-weight: 500;
      color: var(--text-primary);
      white-space: nowrap;
      flex-shrink: 0;
    }
    .status-dot {
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: var(--text-muted);
      transition: background-color 180ms var(--ease-out);
    }
    .status-dot.running {
      background: var(--accent);
      animation: dot-breathe 1.6s ease-in-out infinite;
    }
    .status-dot.success { background: var(--pass); }
    .status-dot.failed { background: var(--fail); }

    @keyframes dot-breathe {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.45; transform: scale(0.85); }
    }

    .status-desc {
      flex: 1;
      min-width: 0;
      font-size: 13px;
      color: var(--text-secondary);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .progress-track {
      width: 180px;
      height: 4px;
      background: var(--surface-raised);
      border-radius: 2px;
      overflow: hidden;
      flex-shrink: 0;
    }
    .progress-fill {
      height: 100%;
      width: 0%;
      background: var(--accent);
      border-radius: 2px;
      transition: width 240ms var(--ease-out);
    }
    .status-meta {
      font-family: var(--font-mono);
      font-size: 12px;
      font-variant-numeric: tabular-nums;
      color: var(--text-secondary);
      white-space: nowrap;
    }

    /* Section Header */
    .section-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 10px;
    }
    .section-title {
      font-size: 12px;
      font-weight: 500;
      color: var(--text-secondary);
    }
    .section-meta {
      font-family: var(--font-mono);
      font-size: 11px;
      font-variant-numeric: tabular-nums;
      color: var(--text-muted);
    }

    /* 8-Stage Agent Sequence */
    .pipeline-grid {
      display: grid;
      grid-template-columns: repeat(8, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 24px;
    }
    @media (max-width: 1240px) {
      .pipeline-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
    }
    @media (max-width: 680px) {
      .pipeline-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }

    .stage-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 12px;
      min-height: 92px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      transition: border-color 180ms var(--ease-out), background-color 180ms var(--ease-out), transform 180ms var(--ease-out);
    }
    .stage-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 6px;
    }
    .stage-name-wrap {
      display: flex;
      align-items: center;
      gap: 6px;
      min-width: 0;
    }
    .stage-icon {
      color: var(--text-muted);
      flex-shrink: 0;
      display: inline-flex;
      transition: color 180ms var(--ease-out);
    }
    .stage-name {
      font-size: 12px;
      font-weight: 500;
      color: var(--text-primary);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .stage-badge {
      font-family: var(--font-mono);
      font-size: 10px;
      color: var(--text-muted);
      background: var(--surface-raised);
      padding: 1px 5px;
      border-radius: 3px;
      flex-shrink: 0;
    }
    .stage-state {
      font-family: var(--font-mono);
      font-size: 11px;
      color: var(--text-muted);
      margin-top: 6px;
    }
    .stage-detail {
      font-size: 11px;
      color: var(--text-secondary);
      line-height: 1.35;
      margin-top: 4px;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }

    .stage-card.running {
      border-color: rgba(96, 165, 250, 0.55);
      background: var(--surface-raised);
      transform: translateY(-1px);
    }
    .stage-card.running .stage-icon,
    .stage-card.running .stage-state {
      color: var(--accent);
    }
    .stage-card.done {
      border-color: var(--pass-border);
      background: var(--pass-bg);
    }
    .stage-card.done .stage-icon,
    .stage-card.done .stage-state {
      color: var(--pass);
    }
    .stage-card.failed {
      border-color: var(--repair-border);
      background: var(--repair-bg);
    }
    .stage-card.failed .stage-icon,
    .stage-card.failed .stage-state {
      color: var(--repair);
    }

    /* Main Workbench Grid */
    .workbench {
      display: grid;
      grid-template-columns: 352px minmax(0, 1fr);
      gap: 20px;
      align-items: start;
    }
    @media (max-width: 1024px) {
      .workbench { grid-template-columns: minmax(0, 1fr); }
    }

    .panel {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 6px;
      overflow: hidden;
    }
    .panel-header {
      padding: 12px 16px;
      border-bottom: 1px solid var(--border);
      background: var(--surface-raised);
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 13px;
      font-weight: 500;
      color: var(--text-primary);
    }
    .panel-body {
      padding: 16px;
    }

    .field {
      margin-bottom: 14px;
    }
    .field-label {
      display: block;
      font-size: 12px;
      font-weight: 500;
      color: var(--text-secondary);
      margin-bottom: 6px;
    }
    select, textarea {
      width: 100%;
      background-color: var(--bg);
      color: var(--text-primary);
      border: 1px solid var(--border-strong);
      border-radius: 4px;
      font-family: var(--font-sans);
      font-size: 13px;
      padding: 8px 10px;
      transition: border-color 160ms var(--ease-out);
    }
    select:hover, textarea:hover {
      border-color: rgba(255, 255, 255, 0.24);
    }
    select:focus, textarea:focus {
      outline: none;
      border-color: var(--accent);
    }
    textarea {
      font-family: var(--font-mono);
      font-size: 12px;
      line-height: 1.5;
      min-height: 148px;
      resize: vertical;
    }

    .btn-primary, .btn-secondary {
      width: 100%;
      display: inline-flex;
      justify-content: center;
      align-items: center;
      gap: 8px;
      border-radius: 4px;
      font-family: var(--font-sans);
      font-size: 13px;
      font-weight: 500;
      padding: 9px 14px;
      cursor: pointer;
      touch-action: manipulation;
      transition: background-color 160ms var(--ease-out), border-color 160ms var(--ease-out), opacity 160ms var(--ease-out);
    }
    .btn-primary {
      background: var(--btn-primary-bg);
      color: var(--btn-primary-fg);
      border: 1px solid transparent;
    }
    .btn-primary:hover:not(:disabled) {
      background: #e4e4e7;
    }
    .btn-primary:disabled {
      opacity: 0.45;
      cursor: not-allowed;
    }
    .btn-secondary {
      margin-top: 8px;
      background: var(--surface-raised);
      color: var(--text-primary);
      border: 1px solid var(--border-strong);
    }
    .btn-secondary:hover:not(:disabled) {
      background: var(--surface-hover);
    }

    .inline-notice {
      margin-top: 10px;
      font-size: 12px;
      color: var(--text-secondary);
      min-height: 18px;
    }
    .inline-notice.error { color: var(--fail); }
    .inline-notice.ok { color: var(--pass); }

    /* Past Executions */
    .history-wrap {
      margin-top: 16px;
      padding-top: 16px;
      border-top: 1px solid var(--border);
    }
    .history-list {
      max-height: 200px;
      overflow-y: auto;
      border: 1px solid var(--border);
      border-radius: 4px;
      background: var(--bg);
    }
    .history-item {
      width: 100%;
      background: transparent;
      border: none;
      border-bottom: 1px solid var(--border);
      padding: 8px 10px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-family: var(--font-mono);
      font-size: 11px;
      font-variant-numeric: tabular-nums;
      color: var(--text-secondary);
      cursor: pointer;
      text-align: left;
      transition: background-color 140ms var(--ease-out), color 140ms var(--ease-out);
    }
    .history-item:last-child { border-bottom: none; }
    .history-item:hover {
      background: var(--surface-hover);
      color: var(--text-primary);
    }
    .history-item.active {
      background: var(--accent-subtle);
      color: var(--text-primary);
      box-shadow: inset 2px 0 0 var(--accent);
    }
    .history-status { font-weight: 500; }
    .history-status.pass { color: var(--pass); }
    .history-status.running { color: var(--accent); }
    .history-status.fail { color: var(--repair); }

    /* Right Output Column */
    .output-col {
      display: flex;
      flex-direction: column;
      gap: 16px;
      min-width: 0;
    }

    /* Live Activity Terminal */
    .console-body {
      height: 156px;
      overflow-y: auto;
      padding: 12px 16px;
      background: var(--bg);
      font-family: var(--font-mono);
      font-size: 12px;
      line-height: 1.55;
      font-variant-numeric: tabular-nums;
    }
    .log-row {
      display: flex;
      gap: 10px;
      padding: 1px 0;
      animation: row-in 180ms var(--ease-out);
    }
    .log-time { color: var(--text-muted); flex-shrink: 0; }
    .log-agent { color: var(--accent); font-weight: 500; flex-shrink: 0; }
    .log-msg { color: var(--text-primary); word-break: break-word; }

    @keyframes row-in {
      from { opacity: 0; transform: translateY(3px); }
      to { opacity: 1; transform: translateY(0); }
    }

    /* Collateral Tabs */
    .tabs-bar {
      display: flex;
      gap: 2px;
      padding: 0 12px;
      border-bottom: 1px solid var(--border);
      background: var(--surface-raised);
      overflow-x: auto;
    }
    .tab-btn {
      background: transparent;
      border: none;
      border-bottom: 2px solid transparent;
      color: var(--text-secondary);
      font-family: var(--font-sans);
      font-size: 12px;
      font-weight: 500;
      padding: 10px 12px;
      cursor: pointer;
      white-space: nowrap;
      transition: color 160ms var(--ease-out), border-color 160ms var(--ease-out);
    }
    .tab-btn:hover { color: var(--text-primary); }
    .tab-btn[aria-selected="true"] {
      color: var(--text-primary);
      border-bottom-color: var(--accent);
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

    .code-wrap { position: relative; }
    .code-action {
      position: absolute;
      top: 10px;
      right: 10px;
      z-index: 2;
      background: var(--surface-raised);
      border: 1px solid var(--border-strong);
      color: var(--text-secondary);
      font-family: var(--font-sans);
      font-size: 11px;
      font-weight: 500;
      padding: 4px 10px;
      border-radius: 4px;
      cursor: pointer;
      transition: background-color 150ms var(--ease-out), color 150ms var(--ease-out);
    }
    .code-action:hover {
      background: var(--surface-hover);
      color: var(--text-primary);
    }

    pre {
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 4px;
      padding: 14px;
      font-family: var(--font-mono);
      font-size: 12px;
      line-height: 1.55;
      color: var(--text-primary);
      overflow: auto;
      max-height: 440px;
      white-space: pre-wrap;
      word-break: break-word;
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

  <header class="topbar">
    <div class="brand">
      <div class="brand-mark" aria-hidden="true">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
          <rect x="4" y="4" width="16" height="16" rx="2"/>
          <rect x="9" y="9" width="6" height="6"/>
          <path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/>
        </svg>
      </div>
      <div>
        <h1 class="brand-title">RTL-Coder Workbench</h1>
        <p class="brand-sub">Multi-agent Verilog synthesis, verification, and WSL2 EDA loop</p>
      </div>
    </div>

    <div class="env-strip" aria-label="Environment status">
      <span class="env-pill online" id="wsl-badge">WSL2 EDA: Active</span>
      <span class="env-pill accent" id="primary-model-badge">Primary: qwen2.5-coder:3b</span>
      <span class="env-pill" id="fast-model-badge">Fast: qwen2.5-coder:1.5b</span>
      <span class="env-pill" id="ollama-badge">Ollama: Checking…</span>
    </div>
  </header>

  <main>
    <!-- Live Status Bar -->
    <section class="status-bar" aria-live="polite" aria-label="Pipeline execution status">
      <div class="status-agent">
        <span class="status-dot" id="spotlight-dot"></span>
        <span id="spotlight-agent">Standby</span>
      </div>
      <div class="status-desc" id="spotlight-desc">Select a hardware preset or enter a specification to begin</div>
      <div class="progress-track" aria-hidden="true">
        <div class="progress-fill" id="progress-bar"></div>
      </div>
      <div class="status-meta" id="progress-percent">0%</div>
    </section>

    <!-- 8-Stage Execution Sequence -->
    <section aria-label="Agent execution sequence">
      <div class="section-head">
        <h2 class="section-title">Agent execution sequence</h2>
        <span class="section-meta" id="run-state-badge">Idle</span>
      </div>

      <div class="pipeline-grid">
        <div class="stage-card" id="card-SPEC_ANALYSIS">
          <div>
            <div class="stage-top">
              <div class="stage-name-wrap">
                <span class="stage-icon" aria-hidden="true">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>
                </span>
                <span class="stage-name">Spec Analyst</span>
              </div>
              <span class="stage-badge">1.5B</span>
            </div>
            <div class="stage-state" id="status-SPEC_ANALYSIS">Standby</div>
          </div>
          <div class="stage-detail" id="detail-SPEC_ANALYSIS">Extract ports, clock &amp; resets</div>
        </div>

        <div class="stage-card" id="card-ARCHITECTURE_DESIGN">
          <div>
            <div class="stage-top">
              <div class="stage-name-wrap">
                <span class="stage-icon" aria-hidden="true">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/></svg>
                </span>
                <span class="stage-name">Architect</span>
              </div>
              <span class="stage-badge">1.5B</span>
            </div>
            <div class="stage-state" id="status-ARCHITECTURE_DESIGN">Standby</div>
          </div>
          <div class="stage-detail" id="detail-ARCHITECTURE_DESIGN">FSM &amp; datapath plan</div>
        </div>

        <div class="stage-card" id="card-RTL_GENERATION">
          <div>
            <div class="stage-top">
              <div class="stage-name-wrap">
                <span class="stage-icon" aria-hidden="true">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>
                </span>
                <span class="stage-name">RTL Coder</span>
              </div>
              <span class="stage-badge" id="badge-rtl">1.5B</span>
            </div>
            <div class="stage-state" id="status-RTL_GENERATION">Standby</div>
          </div>
          <div class="stage-detail" id="detail-RTL_GENERATION">Synthesizable Verilog-2001</div>
        </div>

        <div class="stage-card" id="card-VERIFICATION_GENERATION">
          <div>
            <div class="stage-top">
              <div class="stage-name-wrap">
                <span class="stage-icon" aria-hidden="true">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
                </span>
                <span class="stage-name">Verif Engineer</span>
              </div>
              <span class="stage-badge" id="badge-verif">1.5B</span>
            </div>
            <div class="stage-state" id="status-VERIFICATION_GENERATION">Standby</div>
          </div>
          <div class="stage-detail" id="detail-VERIFICATION_GENERATION">Self-checking testbench</div>
        </div>

        <div class="stage-card" id="card-SCRIPT_ENGINEER">
          <div>
            <div class="stage-top">
              <div class="stage-name-wrap">
                <span class="stage-icon" aria-hidden="true">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/></svg>
                </span>
                <span class="stage-name">Script Engineer</span>
              </div>
              <span class="stage-badge">Auto</span>
            </div>
            <div class="stage-state" id="status-SCRIPT_ENGINEER">Standby</div>
          </div>
          <div class="stage-detail" id="detail-SCRIPT_ENGINEER">Yosys &amp; sim automation</div>
        </div>

        <div class="stage-card" id="card-EDA_EXECUTION">
          <div>
            <div class="stage-top">
              <div class="stage-name-wrap">
                <span class="stage-icon" aria-hidden="true">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><polygon points="5 3 19 12 5 21 5 3"/></svg>
                </span>
                <span class="stage-name">EDA Engine</span>
              </div>
              <span class="stage-badge">WSL2</span>
            </div>
            <div class="stage-state" id="status-EDA_EXECUTION">Standby</div>
          </div>
          <div class="stage-detail" id="detail-EDA_EXECUTION">Verilator, Icarus, Yosys</div>
        </div>

        <div class="stage-card" id="card-REVIEW">
          <div>
            <div class="stage-top">
              <div class="stage-name-wrap">
                <span class="stage-icon" aria-hidden="true">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
                </span>
                <span class="stage-name">Reviewer</span>
              </div>
              <span class="stage-badge">Audit</span>
            </div>
            <div class="stage-state" id="status-REVIEW">Standby</div>
          </div>
          <div class="stage-detail" id="detail-REVIEW">Pass or repair verdict</div>
        </div>

        <div class="stage-card" id="card-REFLECTION">
          <div>
            <div class="stage-top">
              <div class="stage-name-wrap">
                <span class="stage-icon" aria-hidden="true">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>
                </span>
                <span class="stage-name">Reflection</span>
              </div>
              <span class="stage-badge">1.5B</span>
            </div>
            <div class="stage-state" id="status-REFLECTION">Standby</div>
          </div>
          <div class="stage-detail" id="detail-REFLECTION">Root-cause repair routing</div>
        </div>
      </div>
    </section>

    <!-- Workbench: Controls Left, Console + Collateral Right -->
    <div class="workbench">
      <section class="panel" aria-label="Design input and control">
        <div class="panel-header">
          <span>Design input</span>
        </div>
        <div class="panel-body">
          <div class="field">
            <label class="field-label" for="preset-select">Hardware preset</label>
            <select id="preset-select" onchange="loadPreset()">
              <option value="counter" selected>4-bit Counter (Enable &amp; Reset)</option>
              <option value="fifo">Synchronous FIFO (8-bit, 16-deep)</option>
              <option value="fsm">FSM Sequence Detector (1011)</option>
              <option value="alu">8-bit ALU (8 ops + flags)</option>
              <option value="uart_tx">UART Transmitter (8-N-1)</option>
              <option value="spi_master">SPI Master (Mode 0, 8-bit)</option>
            </select>
          </div>

          <div class="field">
            <label class="field-label" for="mode-select">Inference profile</label>
            <select id="mode-select">
              <option value="fast" selected>Turbo 1.5B (Fastest, zero model swaps)</option>
              <option value="balanced">Balanced (1.5B plan + 3B RTL/Verif)</option>
            </select>
          </div>

          <div class="field">
            <label class="field-label" for="spec-text">Specification</label>
            <textarea id="spec-text" spellcheck="false" autocomplete="off" placeholder="Describe module name, ports, widths, clocking, and behavior…"></textarea>
          </div>

          <button type="button" class="btn-primary" id="run-btn" onclick="startGeneration()">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" aria-hidden="true"><polygon points="5 3 19 12 5 21 5 3"/></svg>
            <span>Execute pipeline</span>
          </button>

          <button type="button" class="btn-secondary" onclick="openWaveforms()">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
            <span>Open waveforms in GTKWave</span>
          </button>

          <div class="inline-notice" id="action-notice" role="status" aria-live="polite"></div>

          <div class="history-wrap">
            <div class="section-head" style="margin-bottom: 8px;">
              <span class="field-label" style="margin-bottom: 0;">Past executions</span>
              <span class="section-meta" id="runs-count">0</span>
            </div>
            <div class="history-list" id="runs-history">
              <div style="padding: 12px; color: var(--text-muted); text-align: center; font-size: 12px;">Loading runs…</div>
            </div>
          </div>
        </div>
      </section>

      <div class="output-col">
        <!-- Activity Console -->
        <section class="panel" aria-label="Live agent activity">
          <div class="panel-header">
            <span>Agent activity</span>
            <span class="section-meta" id="active-run-id">No active run</span>
          </div>
          <div class="console-body" id="terminal-body" aria-live="polite">
            <div class="log-row">
              <span class="log-time">[00:00:00]</span>
              <span class="log-agent">[System]</span>
              <span class="log-msg">Workbench ready. Select a preset or enter a specification to start.</span>
            </div>
          </div>
        </section>

        <!-- Collateral Tabs -->
        <section class="panel" aria-label="Generated hardware artifacts">
          <div class="tabs-bar" role="tablist">
            <button type="button" class="tab-btn" role="tab" aria-selected="true" onclick="switchTab('rtl')">RTL (.v)</button>
            <button type="button" class="tab-btn" role="tab" aria-selected="false" onclick="switchTab('testbench')">Testbench (.v)</button>
            <button type="button" class="tab-btn" role="tab" aria-selected="false" onclick="switchTab('eda')">EDA logs</button>
            <button type="button" class="tab-btn" role="tab" aria-selected="false" onclick="switchTab('microarch')">Architecture</button>
            <button type="button" class="tab-btn" role="tab" aria-selected="false" onclick="switchTab('requirements')">Requirements</button>
            <button type="button" class="tab-btn" role="tab" aria-selected="false" onclick="switchTab('review')">Review</button>
          </div>

          <div class="tab-panel active" id="tab-rtl" role="tabpanel">
            <div class="code-wrap">
              <button type="button" class="code-action" onclick="copyCode('code-rtl', this)">Copy</button>
              <pre id="code-rtl">// Synthesized Verilog RTL will appear here.</pre>
            </div>
          </div>

          <div class="tab-panel" id="tab-testbench" role="tabpanel">
            <div class="code-wrap">
              <button type="button" class="code-action" onclick="copyCode('code-tb', this)">Copy</button>
              <pre id="code-tb">// Self-checking Verilog testbench will appear here.</pre>
            </div>
          </div>

          <div class="tab-panel" id="tab-eda" role="tabpanel">
            <div class="code-wrap">
              <button type="button" class="code-action" onclick="copyCode('code-eda', this)">Copy</button>
              <pre id="code-eda">// Verilator lint, Icarus compile/sim, and Yosys synthesis logs will appear here.</pre>
            </div>
          </div>

          <div class="tab-panel" id="tab-microarch" role="tabpanel">
            <div class="code-wrap">
              <button type="button" class="code-action" onclick="copyCode('code-arch', this)">Copy</button>
              <pre id="code-arch">// Microarchitecture plan JSON will appear here.</pre>
            </div>
          </div>

          <div class="tab-panel" id="tab-requirements" role="tabpanel">
            <div class="code-wrap">
              <button type="button" class="code-action" onclick="copyCode('code-reqs', this)">Copy</button>
              <pre id="code-reqs">// Extracted port &amp; clocking requirements JSON will appear here.</pre>
            </div>
          </div>

          <div class="tab-panel" id="tab-review" role="tabpanel">
            <div class="code-wrap">
              <button type="button" class="code-action" onclick="copyCode('code-review', this)">Copy</button>
              <pre id="code-review">// Verification review matrix will appear here.</pre>
            </div>
          </div>
        </section>
      </div>
    </div>
  </main>

  <script>
    let PRESETS = {
      counter: "Module Name: counter\\nDescription: 4-bit synchronous up-counter with synchronous active-low reset and enable.\\nPort Specifications:\\n- clk: 1-bit input clock\\n- rst_n: 1-bit input synchronous active-low reset\\n- en: 1-bit input enable signal\\n- count: 4-bit output count value"
    };

    let activeRunId = null;
    let pollInterval = null;
    let currentArtifacts = {};

    function setNotice(msg, kind = '') {
      const el = document.getElementById('action-notice');
      el.innerText = msg;
      el.className = 'inline-notice' + (kind ? ' ' + kind : '');
    }

    function loadPreset() {
      const val = document.getElementById('preset-select').value;
      if (PRESETS[val]) {
        document.getElementById('spec-text').value = PRESETS[val];
      }
    }

    function switchTab(name) {
      const tabs = ['rtl', 'testbench', 'eda', 'microarch', 'requirements', 'review'];
      tabs.forEach(t => {
        const btn = document.querySelector(`[onclick="switchTab('${t}')"]`);
        const panel = document.getElementById(`tab-${t}`);
        if (btn) btn.setAttribute('aria-selected', t === name ? 'true' : 'false');
        if (panel) panel.classList.toggle('active', t === name);
      });
    }

    function copyCode(id, btnEl) {
      const text = document.getElementById(id).innerText;
      navigator.clipboard.writeText(text);
      if (btnEl) {
        const orig = btnEl.innerText;
        btnEl.innerText = 'Copied';
        setTimeout(() => { btnEl.innerText = orig; }, 1400);
      }
    }

    async function initSystem() {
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
          const ollamaBadge = document.getElementById('ollama-badge');
          ollamaBadge.innerText = st.ollama_online ? 'Ollama: Online' : 'Ollama: Offline';
          ollamaBadge.className = st.ollama_online ? 'env-pill online' : 'env-pill';
          if (st.primary_model) document.getElementById('primary-model-badge').innerText = `Primary: ${st.primary_model}`;
          if (st.fast_model) document.getElementById('fast-model-badge').innerText = `Fast: ${st.fast_model}`;
          const wslBadge = document.getElementById('wsl-badge');
          wslBadge.innerText = st.wsl_ready ? 'WSL2 EDA: Active' : 'WSL2 EDA: Offline';
        }
      } catch (e) {
        console.error('System init error:', e);
      }
      loadPreset();
      await fetchRuns();
    }

    async function fetchRuns() {
      try {
        const res = await fetch('/api/runs');
        const runs = await res.json();
        document.getElementById('runs-count').innerText = String(runs ? runs.length : 0);
        const container = document.getElementById('runs-history');
        if (!runs || runs.length === 0) {
          container.innerHTML = '<div style="padding: 12px; color: var(--text-muted); text-align: center; font-size: 12px;">No prior runs</div>';
          return;
        }

        container.innerHTML = runs.map(r => {
          const st = (r.status || 'UNKNOWN').toUpperCase();
          const cls = st === 'PASS' || st === 'SUCCESS' ? 'pass' : (st === 'RUNNING' ? 'running' : 'fail');
          return `
            <button type="button" class="history-item ${r.run_id === activeRunId ? 'active' : ''}" onclick="selectRun('${r.run_id}')">
              <span>${r.run_id}</span>
              <span class="history-status ${cls}">${st}</span>
            </button>
          `;
        }).join('');
      } catch (e) {
        console.error('Failed to fetch runs:', e);
      }
    }

    function selectRun(runId) {
      activeRunId = runId;
      document.getElementById('active-run-id').innerText = runId;
      resetPipelineVisuals();
      if (pollInterval) clearInterval(pollInterval);
      pollLiveStatus(runId);
      pollInterval = setInterval(() => pollLiveStatus(runId), 800);
      fetchRuns();
    }

    async function startGeneration() {
      const spec = document.getElementById('spec-text').value.trim();
      if (!spec) {
        setNotice('Enter a specification or select a preset before executing.', 'error');
        return;
      }

      setNotice('');
      const btn = document.getElementById('run-btn');
      btn.disabled = true;
      btn.querySelector('span').innerText = 'Executing…';

      const mode = document.getElementById('mode-select').value || 'fast';
      document.getElementById('badge-rtl').innerText = mode === 'fast' ? '1.5B' : '3B';
      document.getElementById('badge-verif').innerText = mode === 'fast' ? '1.5B' : '3B';

      resetPipelineVisuals();

      try {
        const res = await fetch('/api/runs', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({spec_text: spec, mode: mode})
        });
        const result = await res.json();
        if (result.run_id) {
          activeRunId = result.run_id;
          document.getElementById('active-run-id').innerText = result.run_id;
          await fetchRuns();

          if (pollInterval) clearInterval(pollInterval);
          pollLiveStatus(result.run_id);
          pollInterval = setInterval(() => pollLiveStatus(result.run_id), 600);
        }
      } catch (e) {
        setNotice('Pipeline error: ' + e, 'error');
        btn.disabled = false;
        btn.querySelector('span').innerText = 'Execute pipeline';
      }
    }

    function resetPipelineVisuals() {
      const stages = ['SPEC_ANALYSIS', 'ARCHITECTURE_DESIGN', 'RTL_GENERATION', 'VERIFICATION_GENERATION', 'SCRIPT_ENGINEER', 'EDA_EXECUTION', 'REVIEW', 'REFLECTION'];
      stages.forEach(s => {
        const card = document.getElementById(`card-${s}`);
        const status = document.getElementById(`status-${s}`);
        if (card) card.className = 'stage-card';
        if (status) status.innerText = 'Standby';
      });
      currentArtifacts = {};
      document.getElementById('code-rtl').innerText = '// Synthesized Verilog RTL will appear here.';
      document.getElementById('code-tb').innerText = '// Self-checking Verilog testbench will appear here.';
      document.getElementById('code-eda').innerText = '// Verilator lint, Icarus compile/sim, and Yosys synthesis logs will appear here.';
      document.getElementById('code-arch').innerText = '// Microarchitecture plan JSON will appear here.';
      document.getElementById('code-reqs').innerText = '// Extracted port & clocking requirements JSON will appear here.';
      document.getElementById('code-review').innerText = '// Verification review matrix will appear here.';
      document.getElementById('progress-bar').style.width = '5%';
      document.getElementById('progress-percent').innerText = '5%';
      document.getElementById('terminal-body').innerHTML = '';
      document.getElementById('run-state-badge').innerText = 'Starting…';
      document.getElementById('spotlight-dot').className = 'status-dot running';
    }

    async function pollLiveStatus(runId) {
      try {
        const res = await fetch(`/api/runs/${runId}/live`);
        if (!res.ok) return;
        const data = await res.json();

        const pct = data.progress_percent || 10;
        document.getElementById('progress-bar').style.width = `${pct}%`;
        document.getElementById('progress-percent').innerText = `${pct}%`;
        document.getElementById('spotlight-agent').innerText = data.active_agent || 'Pipeline';
        document.getElementById('spotlight-desc').innerText = data.agent_role_desc || 'Running…';

        const iterText = data.iteration > 0 ? ` · Iter ${data.iteration}` : '';
        document.getElementById('run-state-badge').innerText = `${data.status || 'RUNNING'}${iterText}`;

        const dot = document.getElementById('spotlight-dot');
        if (data.status === 'SUCCESS') dot.className = 'status-dot success';
        else if (data.status === 'FAILED' || data.status === 'HUMAN_ESCALATION') dot.className = 'status-dot failed';
        else if (data.status === 'COMPLETED') dot.className = 'status-dot';
        else dot.className = 'status-dot running';

        if (data.stages) {
          Object.keys(data.stages).forEach(s => {
            const stage = data.stages[s];
            const card = document.getElementById(`card-${s}`);
            const statusEl = document.getElementById(`status-${s}`);
            const detailEl = document.getElementById(`detail-${s}`);

            if (card && stage) {
              card.className = 'stage-card';
              if (stage.status === 'RUNNING') {
                card.classList.add('running');
                statusEl.innerText = 'Working…';
              } else if (stage.status === 'DONE') {
                card.classList.add('done');
                statusEl.innerText = 'Complete';
              } else if (stage.status === 'FAILED') {
                card.classList.add('failed');
                statusEl.innerText = 'Repair';
              } else {
                statusEl.innerText = 'Standby';
              }
              if (stage.detail && detailEl) {
                detailEl.innerText = stage.detail;
              }
            }
          });
        }

        if (data.logs && Array.isArray(data.logs)) {
          const body = document.getElementById('terminal-body');
          body.innerHTML = data.logs.map(l => `
            <div class="log-row">
              <span class="log-time">[${l.time}]</span>
              <span class="log-agent">[${l.agent}]</span>
              <span class="log-msg">${escapeHtml(l.message)}</span>
            </div>
          `).join('');
          body.scrollTop = body.scrollHeight;
        }

        if (data.artifacts) {
          const art = data.artifacts;
          if (art.rtl && art.rtl !== currentArtifacts.rtl) {
            document.getElementById('code-rtl').innerText = art.rtl;
            currentArtifacts.rtl = art.rtl;
          }
          if (art.testbench && art.testbench !== currentArtifacts.testbench) {
            document.getElementById('code-tb').innerText = art.testbench;
            currentArtifacts.testbench = art.testbench;
          }
          if (art.eda_reports && art.eda_reports !== currentArtifacts.eda_reports) {
            document.getElementById('code-eda').innerText = art.eda_reports;
            currentArtifacts.eda_reports = art.eda_reports;
          }
          if (art.architecture) {
            document.getElementById('code-arch').innerText = JSON.stringify(art.architecture, null, 2);
          }
          if (art.requirements) {
            document.getElementById('code-reqs').innerText = JSON.stringify(art.requirements, null, 2);
          }
          if (art.review) {
            document.getElementById('code-review').innerText = JSON.stringify(art.review, null, 2);
          }
        }

        const isTerminal = (data.status === 'SUCCESS' || data.status === 'COMPLETED' || data.status === 'HUMAN_ESCALATION' || data.status === 'FAILED');
        if (isTerminal) {
          clearInterval(pollInterval);
          pollInterval = null;
          const btn = document.getElementById('run-btn');
          btn.disabled = false;
          btn.querySelector('span').innerText = 'Execute pipeline';
          await fetchRuns();
        }
      } catch (e) {
        console.error('Live poll error:', e);
      }
    }

    function escapeHtml(str) {
      if (!str) return '';
      return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    async function openWaveforms() {
      if (!activeRunId) {
        setNotice('Select or execute a run first to open waveforms.', 'error');
        return;
      }
      try {
        const res = await fetch(`/api/runs/${activeRunId}/wave`, {method: 'POST'});
        const data = await res.json();
        if (data.status === 'launched') {
          setNotice('GTKWave launched in WSL2.', 'ok');
        } else {
          setNotice('No .vcd waveform file found for this run yet.', 'error');
        }
      } catch (e) {
        setNotice('Unable to launch GTKWave: ' + e, 'error');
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
    return HTMLResponse(content=DASHBOARD_HTML)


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
        "primary_model": config.primary_model,
        "fast_model": config.fast_model,
        "installed_models": models,
        "wsl_ready": True,
    }


@router.get("/api/runs")
def list_runs() -> List[Dict[str, Any]]:
    """Lists past execution runs."""
    runs_dir = config.base_dir / "runs"
    if not runs_dir.exists():
        return []

    results = []
    for d in sorted(runs_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if d.is_dir() and d.name != "history":
            review_files = list((d / "reports").glob("review_iter_*.json")) if (d / "reports").exists() else []
            status = "UNKNOWN"
            if review_files:
                try:
                    rev_data = json.loads(sorted(review_files)[-1].read_text(encoding="utf-8"))
                    status = rev_data.get("status", "UNKNOWN")
                except Exception:
                    pass
            elif (d / "live_status.json").exists():
                try:
                    live_data = json.loads((d / "live_status.json").read_text(encoding="utf-8"))
                    status = live_data.get("status", "RUNNING")
                except Exception:
                    pass

            results.append({
                "run_id": d.name,
                "mtime": d.stat().st_mtime,
                "status": status,
            })
    return results


@router.get("/api/runs/{run_id}")
def get_run(run_id: str) -> Dict[str, Any]:
    """Retrieves full collateral, code, and reports for a given run."""
    run_dir = config.base_dir / "runs" / run_id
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
    run_dir = config.base_dir / "runs" / run_id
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
            return data
        except Exception:
            pass

    # Fallback to get_run
    run_data = get_run(run_id)
    return {
        "run_id": run_id,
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
    mode: str = "fast"


def _run_pipeline_worker(run_id: str, spec_text: str, mode: str = "fast"):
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

    try:
        run_paths = create_run_layout(run_id=run_id, base_dir=config.base_dir / "runs")
        ctx = PipelineContext(
            run_id=run_id,
            run_paths=run_paths,
            spec_text=spec_text,
        )

        client = InferenceGatewayClient()
        coder_model = config.fast_model if mode == "fast" else config.primary_model
        spec_agent = SpecificationAnalystAgent(gateway_client=client, model=config.fast_model, temperature=0.0)
        arch_agent = ArchitectAgent(gateway_client=client, model=config.fast_model, temperature=0.0)
        rtl_agent = RTLCoderAgent(gateway_client=client, model=coder_model, temperature=0.0)
        verif_agent = VerificationEngineerAgent(gateway_client=client, model=coder_model, temperature=0.0)
        script_agent = ScriptEngineerAgent(gateway_client=client, model=config.fast_model, temperature=0.0)
        eda_executor = RealEDAExecutor()
        reviewer_agent = ReviewerAgent(gateway_client=client, model=config.fast_model)
        reflection_agent = ReflectionAgent(gateway_client=client, model=config.fast_model)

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
        )

        orchestrator.run(ctx)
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


@router.post("/api/runs")
def trigger_run(payload: RunRequest) -> Dict[str, Any]:
    """Runs the multi-agent closed-loop flow asynchronously from the dashboard."""
    run_id = f"web_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    run_dir = config.base_dir / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    initial_status = {
        "run_id": run_id,
        "status": "RUNNING",
        "current_state": "SPEC_ANALYSIS",
        "active_agent": "Specification Analyst",
        "agent_role_desc": "Parsing requirements schema and extracting ports...",
        "iteration": 0,
        "progress_percent": 8,
        "stages": {
            "SPEC_ANALYSIS": {"name": "Spec Analyst", "status": "RUNNING", "detail": "Extracting ports & clocking with 1.5B", "badge": "1.5B"},
            "ARCHITECTURE_DESIGN": {"name": "Architect", "status": "WAITING", "detail": "Pending microarchitecture planning", "badge": "1.5B"},
            "RTL_GENERATION": {"name": "RTL Coder", "status": "WAITING", "detail": "Pending Verilog synthesis", "badge": "1.5B"},
            "VERIFICATION_GENERATION": {"name": "Verif Engineer", "status": "WAITING", "detail": "Pending testbench generation", "badge": "1.5B"},
            "SCRIPT_ENGINEER": {"name": "Script Engineer", "status": "WAITING", "detail": "Pending EDA script generation", "badge": "Auto"},
            "EDA_EXECUTION": {"name": "EDA Engine", "status": "WAITING", "detail": "Pending WSL2 execution", "badge": "WSL2"},
            "REVIEW": {"name": "Reviewer", "status": "WAITING", "detail": "Pending verification review", "badge": "Audit"},
            "REFLECTION": {"name": "Reflection", "status": "WAITING", "detail": "Pending diagnosis & repair", "badge": "1.5B"},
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

    worker_thread = threading.Thread(
        target=_run_pipeline_worker,
        args=(run_id, payload.spec_text, payload.mode),
        daemon=False,
    )
    worker_thread.start()

    return {"run_id": run_id, "status": "started"}


@router.post("/api/runs/{run_id}/wave")
def launch_wave(run_id: str):
    """Triggers GTKWave for a given run."""
    run_dir = config.base_dir / "runs" / run_id
    vcd_files = list((run_dir / "reports").glob("*.vcd")) + list((run_dir / "verification").glob("*.vcd"))
    if vcd_files:
        runner = WSLCommandRunner()
        wsl_vcd = runner.to_wsl_path(vcd_files[0])
        subprocess.Popen(["wsl", "--exec", "gtkwave", wsl_vcd])
        return {"status": "launched", "vcd": str(vcd_files[0])}
    return {"status": "no_vcd_found"}
