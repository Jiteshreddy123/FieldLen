"use client";

import { FormEvent, useState } from "react";
import {
  Assignment,
  CheckIn,
  DashboardSummary,
  DataQualityWarning,
  OperationsBriefResponse,
  generateOperationsBrief,
  getAttachmentUrl,
  searchCheckIns,
} from "@/lib/api";

interface SupervisorDashboardProps {
  summary: DashboardSummary;
  assignments: Assignment[];
  checkins: CheckIn[];
  qualityWarnings: DataQualityWarning[];
}

const DEFAULT_QUERY =
  "Which areas are falling behind, and are there any data quality issues that supervisors should investigate?";

const SEVERITY_BADGE: Record<DataQualityWarning["severity"], string> = {
  high: "bg-rose-50 text-rose-700 border-rose-200",
  medium: "bg-amber-50 text-amber-800 border-amber-200",
  low: "bg-slate-100 text-slate-700 border-slate-200",
};

export default function SupervisorDashboard({
  summary,
  assignments,
  checkins,
  qualityWarnings,
}: SupervisorDashboardProps) {
  const [query, setQuery] = useState(DEFAULT_QUERY);
  const [brief, setBrief] = useState<OperationsBriefResponse | null>(null);
  const [briefLoading, setBriefLoading] = useState(false);
  const [briefError, setBriefError] = useState<string | null>(null);

  // OpenSearch check-in search state
  const [searchTerm, setSearchTerm] = useState("");
  const [filteredCheckins, setFilteredCheckins] = useState<CheckIn[] | null>(null);
  const [searchEngine, setSearchEngine] = useState<string | null>(null);
  const [searchLoading, setSearchLoading] = useState(false);

  async function handleSearchCheckins(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const q = searchTerm.trim();
    if (!q) {
      setFilteredCheckins(null);
      setSearchEngine(null);
      return;
    }
    try {
      setSearchLoading(true);
      const res = await searchCheckIns(q);
      setFilteredCheckins(res.results);
      setSearchEngine(res.engine);
    } finally {
      setSearchLoading(false);
    }
  }

  async function handleGenerateBrief() {
    try {
      setBriefLoading(true);
      setBriefError(null);
      const result = await generateOperationsBrief(query.trim() || DEFAULT_QUERY);
      setBrief(result);
    } catch (err) {
      setBriefError(
        err instanceof Error
          ? err.message
          : "Failed to generate AI operations brief."
      );
    } finally {
      setBriefLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold">Supervisor Overview</h2>
          <p className="text-sm text-slate-500">
            Live SQLite progress rollup, automated data-quality flags, FTS5
            search, and Strands multi-agent briefing ({summary.storage}).
          </p>
        </div>
      </div>

      {/* KPI Summary Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-slate-500">Assigned Households</p>
          <p className="mt-1 text-2xl font-semibold">
            {summary.total_assigned_households}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-slate-500">Completed Households</p>
          <p className="mt-1 text-2xl font-semibold">
            {summary.total_completed_households}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-slate-500">Overall Completion</p>
          <p className="mt-1 text-2xl font-semibold">
            {summary.overall_completion_pct}%
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-slate-500">Active / Delayed Areas</p>
          <p className="mt-1 text-2xl font-semibold">
            {summary.active_areas}{" "}
            <span className="text-sm font-normal text-amber-700">
              ({summary.delayed_areas.length} delayed)
            </span>
          </p>
        </div>
      </div>

      {/* Area-wise Completion & Data Quality Warnings */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-slate-900">
              Area-wise Completion vs. Target
            </h3>
            <span className="text-xs text-slate-500">
              {summary.delayed_areas.length} falling behind
            </span>
          </div>
          <div className="mt-4 space-y-4">
            {assignments.map((a) => {
              const pct =
                a.assigned_households > 0
                  ? Math.round((a.completed_households / a.assigned_households) * 100)
                  : 0;
              const isDelayed = a.status === "delayed" || pct < a.target_completion_pct;
              return (
                <div key={a.assignment_id} className="space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-slate-400">
                        {a.assignment_id}
                      </span>
                      <span className="font-medium text-slate-900">
                        {a.area_name}
                      </span>
                      {isDelayed && (
                        <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                          Delayed
                        </span>
                      )}
                    </div>
                    <span className="text-slate-600">
                      {a.completed_households}/{a.assigned_households} ({pct}% · target{" "}
                      {a.target_completion_pct}%)
                    </span>
                  </div>
                  <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className={`h-full rounded-full ${
                        isDelayed ? "bg-amber-500" : "bg-emerald-600"
                      }`}
                      style={{ width: `${Math.min(pct, 100)}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-slate-900">Data Quality Warnings</h3>
            <span className="rounded-full bg-rose-50 px-2.5 py-0.5 text-xs font-medium text-rose-700">
              {qualityWarnings.length} flagged
            </span>
          </div>

          {qualityWarnings.length === 0 ? (
            <p className="mt-4 text-sm text-emerald-700">
              No data quality anomalies detected across current records.
            </p>
          ) : (
            <ul className="mt-4 space-y-2.5">
              {qualityWarnings.map((w, idx) => (
                <li
                  key={`${w.record_id}-${w.issue_type}-${idx}`}
                  className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-slate-800">
                      {w.record_id} · {w.area_name}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[11px] font-medium uppercase ${
                        SEVERITY_BADGE[w.severity]
                      }`}
                    >
                      {w.severity}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-600">{w.reason}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* Multi-Agent AI Operations Brief */}
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex-1">
            <h3 className="font-semibold text-slate-900">
              AI Operations Brief (Strands Multi-Agent Orchestrator)
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Coordinates Progress Analysis, Data Quality, and Reporting specialist agents using verified record tools.
            </p>
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Supervisor brief query"
              className="mt-3 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>
          <button
            type="button"
            onClick={handleGenerateBrief}
            disabled={briefLoading}
            className="shrink-0 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-slate-800 disabled:opacity-50"
          >
            {briefLoading
              ? "Running Multi-Agent Brief..."
              : "Generate AI Operations Brief"}
          </button>
        </div>

        {briefError && (
          <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
            {briefError}
          </div>
        )}

        {briefLoading && (
          <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
            Orchestrator is invoking ProgressAnalysisAgent, DataQualityAgent, and ReportingAgent sequentially...
          </div>
        )}

        {brief && !briefLoading && (
          <div className="mt-5 space-y-5 border-t border-slate-200 pt-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="rounded-full border border-slate-300 bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                  Provider: {brief.provider_used} ({brief.model_id})
                </span>
                {brief.supporting_record_ids.map((id) => (
                  <span
                    key={id}
                    className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700"
                  >
                    {id}
                  </span>
                ))}
              </div>
            </div>

            {brief.fallback_reason && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                <strong>Fallback Active:</strong> {brief.fallback_reason}
              </div>
            )}

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Executive Summary
              </p>
              <p className="mt-1 text-sm text-slate-900">
                {brief.executive_summary}
              </p>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">
                  Verified Facts (Tool-Grounded)
                </p>
                <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs text-slate-800">
                  {brief.verified_facts.map((fact, idx) => (
                    <li key={idx}>{fact}</li>
                  ))}
                </ul>
              </div>

              <div className="rounded-lg border border-amber-200 bg-amber-50/50 p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-amber-900">
                  Possible Explanations (Hypotheses — Unverified)
                </p>
                <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs text-slate-800">
                  {brief.possible_explanations.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 p-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Recommended Supervisor Follow-up Actions
              </p>
              <ul className="mt-2 list-decimal space-y-1 pl-4 text-xs text-slate-800">
                {brief.recommended_actions.map((action, idx) => (
                  <li key={idx}>{action}</li>
                ))}
              </ul>
            </div>

            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Agent Execution Trace
              </p>
              <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                {brief.execution_trace.map((step, idx) => (
                  <div
                    key={`${step.agent_name}-${idx}`}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-semibold text-slate-900">
                        {step.agent_name}
                      </span>
                      <span className="font-mono text-[11px] text-slate-500">
                        {step.duration_ms}ms
                      </span>
                    </div>
                    <p className="mt-0.5 text-[11px] text-slate-500">{step.role}</p>
                    <p className="mt-1.5 text-slate-700">{step.detail}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </section>

      {/* Recent Check-ins Table + OpenSearch Search */}
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="font-semibold text-slate-900">Recent Check-ins</h3>
            {searchEngine && (
              <p className="text-xs text-slate-500">
                Showing {filteredCheckins?.length ?? 0} match(es) via{" "}
                <code>{searchEngine}</code>
              </p>
            )}
          </div>
          <form onSubmit={handleSearchCheckins} className="flex gap-2">
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search notes, area, or CHK-ID..."
              aria-label="Search check-ins"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
            />
            <button
              type="submit"
              disabled={searchLoading}
              className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              {searchLoading ? "Searching..." : "Search"}
            </button>
            {filteredCheckins && (
              <button
                type="button"
                onClick={() => {
                  setSearchTerm("");
                  setFilteredCheckins(null);
                  setSearchEngine(null);
                }}
                className="rounded-lg px-2 py-1.5 text-xs text-slate-500 hover:text-slate-800"
              >
                Clear
              </button>
            )}
          </form>
        </div>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs text-slate-500">
              <tr>
                <th className="py-2 pr-4">ID</th>
                <th className="py-2 pr-4">Area</th>
                <th className="py-2 pr-4">Enumerator</th>
                <th className="py-2 pr-4">Progress</th>
                <th className="py-2 pr-4">Attachment Key</th>
                <th className="py-2">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(filteredCheckins ?? checkins).map((item) => (
                <tr key={item.checkin_id}>
                  <td className="py-2.5 pr-4 font-mono text-xs text-slate-600">
                    {item.checkin_id}
                  </td>
                  <td className="py-2.5 pr-4 font-medium">{item.area_name}</td>
                  <td className="py-2.5 pr-4 text-slate-600">
                    {item.enumerator_name}
                  </td>
                  <td className="py-2.5 pr-4">
                    {item.completed_households} / {item.total_assigned_households}
                  </td>
                  <td className="py-2.5 pr-4 font-mono text-xs text-slate-500">
                    {item.attachment_key ? (
                      item.attachment_key.startsWith("uploads/synthetic/") ? (
                        <span>{item.attachment_key}</span>
                      ) : (
                        <a
                          href={getAttachmentUrl(item.attachment_key)}
                          target="_blank"
                          rel="noreferrer"
                          className="text-sky-700 underline hover:text-sky-900"
                        >
                          {item.attachment_key}
                        </a>
                      )
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="py-2.5 text-slate-600">
                    {item.notes?.trim() ? (
                      item.notes
                    ) : (
                      <span className="italic text-amber-700">Missing notes</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
