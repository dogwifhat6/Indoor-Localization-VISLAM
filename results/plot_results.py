"""Render aggregate comparison figures from the submitted results table."""

from pathlib import Path
import csv

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
METHODS = ['M', 'E0', 'E1', 'E2']
COLORS = ['#64748b', '#2563a6', '#178174', '#c1742f']
HATCHES = ['', '//', '..', '\\\\']
LABELS = ['1  Simple path', '2  Marker loss', '3  Closed loop', '4  Repeat run', '5  Difficult']


def load_rows():
    with (ROOT / 'metrics.csv').open(newline='') as stream:
        return {(int(row['experiment_id']), row['estimator']): row for row in csv.DictReader(stream)}


def draw(ax, records, metric, title, unit, upper=None):
    positions = np.arange(5)
    width = 0.19
    for index, (method, color, hatch) in enumerate(zip(METHODS, COLORS, HATCHES)):
        centers = positions + (index - 1.5) * width
        for experiment, center in enumerate(centers, start=1):
            row = records.get((experiment, method))
            if row is None or row[metric] == 'n/a':
                ax.text(center, 0.025, 'Not supplied', rotation=90, ha='center', va='bottom',
                        fontsize=8, color='#475569', transform=ax.get_xaxis_transform())
                continue
            value = float(row[metric])
            ax.bar(center, value, width=width * 0.9, color=color, hatch=hatch,
                   edgecolor='white', linewidth=0.5, label=method if experiment == 1 else None)
            ax.annotate(row[metric], (center, value), xytext=(0, 4), textcoords='offset points',
                        ha='center', fontsize=8.3, color='#27384a')
    ax.set_title(title, loc='left', fontweight='bold', fontsize=13, pad=15)
    ax.set_ylabel(unit, labelpad=9)
    ax.set_xticks(positions, LABELS, fontsize=10)
    maximum = max(float(row[metric]) for row in records.values() if row[metric] != 'n/a')
    ax.set_ylim(0, upper if upper is not None else maximum * 1.22)
    ax.set_xlim(-0.58, 4.58)
    ax.grid(axis='y', color='#e2e8f0', linewidth=0.7)
    ax.set_axisbelow(True)
    ax.tick_params(axis='both', length=0, pad=8)
    for spine in ax.spines.values():
        spine.set_visible(False)


def save(fig, name, axes):
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='upper right', ncol=4, frameon=False, bbox_to_anchor=(0.98, 0.99))
    fig.text(0.065, 0.025, 'Source: team-reported experiment summary. Values retain the supplied precision.',
             fontsize=9, color='#526277')
    fig.subplots_adjust(left=0.075, right=0.98, top=0.84, bottom=0.16, hspace=0.60)
    target = ROOT / 'figures'
    target.mkdir(exist_ok=True)
    svg = target / f'{name}.svg'
    fig.savefig(svg, metadata={'Creator': None, 'Date': None})
    svg.write_text('\n'.join(line.rstrip() for line in svg.read_text().splitlines()) + '\n')
    plt.close(fig)


def main():
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10,
                         'text.color': '#233b50', 'axes.labelcolor': '#233b50',
                         'xtick.color': '#334155', 'ytick.color': '#475569',
                         'svg.fonttype': 'none', 'svg.hashsalt': 'experiment-results'})
    records = load_rows()
    fig, ax = plt.subplots(figsize=(12, 4.8))
    draw(ax, records, 'ate_rmse_m', 'Reported absolute trajectory error', 'ATE RMSE (m)')
    save(fig, 'ate_comparison', [ax])
    fig, ax = plt.subplots(figsize=(12, 4.8))
    draw(ax, records, 'coverage_pct', 'Reported tracking coverage', 'Frames with pose (%)', upper=114)
    save(fig, 'coverage_comparison', [ax])
    fig, axes = plt.subplots(2, 1, figsize=(12, 8.7))
    draw(axes[0], records, 'checkpoint_rmse_m', 'Reported checkpoint accuracy', 'Checkpoint RMSE (m)')
    draw(axes[1], records, 'endpoint_drift_m', 'Reported endpoint drift', 'Endpoint drift (m)')
    save(fig, 'checkpoint_and_drift', axes)
    fig, axes = plt.subplots(3, 1, figsize=(12, 12))
    draw(axes[0], records, 'loop_closure_error_m', 'Reported loop-closure error', 'Position error (m)')
    draw(axes[1], records, 'relocalization_position_error_m', 'Reported relocalisation position error', 'Position error (m)')
    draw(axes[2], records, 'relocalization_time_s', 'Reported relocalisation time', 'Time (s)')
    save(fig, 'loop_and_relocalization', axes)


if __name__ == '__main__':
    main()
