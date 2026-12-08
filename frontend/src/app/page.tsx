"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import SupervisorDashboard from "@/components/SupervisorDashboard";
import {
  Assignment,
  CheckIn,
  DashboardSummary,
  DataQualityWarning,
  HealthStatus,
  createCheckIn,
  fetchAssignments,
  fetchCheckIns,
  fetchHealth,
  fetchQualityWarnings,
  fetchSummary,
  requestPresignedUpload,
  uploadFileDirectToS3,
} from "@/lib/api";

type Role = "enumerator" | "supervisor";

const STATUS_BADGE: Record<Assignment["status"], string> = {
  on_track: "bg-emerald-50 text-emerald-700 border-emerald-200",
  delayed: "bg-amber-50 text-amber-800 border-amber-200",
  completed: "bg-sky-50 text-sky-700 border-sky-200",
  not_started: "bg-slate-100 text-slate-600 border-slate-200",
};

const STATUS_LABEL: Record<Assignment["status"], string> = {
  on_track: "On Track",
  delayed: "Delayed",
  completed: "Completed",
  not_started: "Not Started",
};

export default function HomePage() {
  const [role, setRole] = useState<Role>("enumerator");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [checkins, setCheckins] = useState<CheckIn[]>([]);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [qualityWarnings, setQualityWarnings] = useState<DataQualityWarning[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Enumerator check-in form state
  const [selectedAssignmentId, setSelectedAssignmentId] = useState<string>("");
  const [completedHouseholds, setCompletedHouseholds] = useState<string>("");
  const [totalAssignedHouseholds, setTotalAssignedHouseholds] = useState<string>("");
  const [notes, setNotes] = useState<string>("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitMessage, setSubmitMessage] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    try {
      setError(null);
      const [
        healthData,
        assignmentData,
        checkinData,
        summaryData,
        warningData,
      ] = await Promise.all([
        fetchHealth(),
        fetchAssignments(),
        fetchCheckIns(),
        fetchSummary(),
        fetchQualityWarnings(),
      ]);

      setHealth(healthData);
      setAssignments(assignmentData);
      setCheckins(checkinData);
      setSummary(summaryData);
      setQualityWarnings(warningData);

      if (assignmentData.length > 0 && !selectedAssignmentId) {
        const first = assignmentData[0];
        setSelectedAssignmentId(first.assignment_id);
        setCompletedHouseholds(String(first.completed_households));
        setTotalAssignedHouseholds(String(first.assigned_households));
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not reach the FieldLens FastAPI backend."
      );
    } finally {
      setLoading(false);
    }
  }, [selectedAssignmentId]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  function handleAssignmentSelect(assignmentId: string) {
    setSelectedAssignmentId(assignmentId);
    const match = assignments.find((a) => a.assignment_id === assignmentId);
    if (match) {
      setCompletedHouseholds(String(match.completed_households));
      setTotalAssignedHouseholds(String(match.assigned_households));
    }
  }

  async function handleCheckInSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitMessage(null);
    setSubmitError(null);

    const completedNum = Number(completedHouseholds);
    const assignedNum = Number(totalAssignedHouseholds);

    if (!selectedAssignmentId) {
      setSubmitError("Please select an assigned area.");
      return;
    }
    if (!Number.isInteger(completedNum) || completedNum < 0) {
      setSubmitError("Completed households must be a non-negative whole number.");
      return;
    }
    if (!Number.isInteger(assignedNum) || assignedNum <= 0) {
      setSubmitError("Total assigned households must be greater than 0.");
      return;
    }

    try {
      setSubmitting(true);
      let attachmentKey: string | null = null;
      let uploadModeNote = "";

      if (selectedFile) {
        const contentType = selectedFile.type || "image/jpeg";
        const presign = await requestPresignedUpload({
          assignment_id: selectedAssignmentId,
          filename: selectedFile.name,
          content_type: contentType,
        });

        if (presign.mode === "s3" && presign.upload_url) {
          await uploadFileDirectToS3(presign.upload_url, selectedFile);
          uploadModeNote = `Uploaded directly to S3 (${presign.object_key}).`;
        } else {
          uploadModeNote = `Recorded mock attachment key (${presign.object_key}) in local mode.`;
        }
        attachmentKey = presign.object_key;
      }

      const created = await createCheckIn({
        assignment_id: selectedAssignmentId,
        completed_households: completedNum,
        total_assigned_households: assignedNum,
        notes: notes.trim() || undefined,
        attachment_key: attachmentKey,
      });

      setSubmitMessage(
        `Check-in ${created.checkin_id} saved for ${created.area_name}. ${uploadModeNote}`.trim()
      );
      setNotes("");
      setSelectedFile(null);
      const fileInput = document.getElementById(
        "checkin-attachment"
      ) as HTMLInputElement | null;
      if (fileInput) fileInput.value = "";

      await loadDashboard();
    } catch (err) {
      setSubmitError(
        err instanceof Error ? err.message : "Failed to submit check-in."
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-sm font-semibold text-white">
                FL
              </span>
              <h1 className="text-xl font-semibold tracking-tight">FieldLens</h1>
              {health && (
                <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
                  API {health.status.toUpperCase()} · {health.data_backend}
                  {health.llm_provider ? ` · ${health.llm_provider}` : ""}
                </span>
              )}
            </div>
            <p className="mt-1 text-sm text-slate-500">
              Agentic Field Operations Monitoring Platform
            </p>
          </div>

          <div
            className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1"
            role="group"
            aria-label="Role switcher"
          >
            <button
              type="button"
              onClick={() => setRole("enumerator")}
              className={`rounded-md px-3.5 py-1.5 text-sm font-medium transition ${
                role === "enumerator"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Enumerator
            </button>
            <button
              type="button"
              onClick={() => setRole("supervisor")}
              className={`rounded-md px-3.5 py-1.5 text-sm font-medium transition ${
                role === "supervisor"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Supervisor
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
        {loading && (
          <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Loading field operations data from FastAPI...
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
            <p className="font-semibold">Backend Connection Error</p>
            <p className="mt-1">{error}</p>
            <p className="mt-2 text-xs text-rose-700">
              Ensure FastAPI is running on <code>http://localhost:8000</code> and
              check AWS credentials if <code>DATA_BACKEND=aws</code>.
            </p>
          </div>
        )}

        {!loading && !error && role === "enumerator" && (
          <div className="grid gap-6 lg:grid-cols-3">
            <section className="space-y-4 lg:col-span-2">
              <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold">Assigned Field Areas</h2>
                  <p className="text-sm text-slate-500">
                    Select an area to submit a field check-in and attachment.
                  </p>
                </div>
                <span className="text-xs font-medium text-slate-500">
                  {assignments.length} assignments
                </span>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                {assignments.map((assignment) => {
                  const pct =
                    assignment.assigned_households > 0
                      ? Math.round(
                          (assignment.completed_households /
                            assignment.assigned_households) *
                            100
                        )
                      : 0;
                  return (
                    <article
                      key={assignment.assignment_id}
                      onClick={() => handleAssignmentSelect(assignment.assignment_id)}
                      className={`cursor-pointer rounded-xl border bg-white p-5 transition ${
                        selectedAssignmentId === assignment.assignment_id
                          ? "border-slate-900 ring-1 ring-slate-900"
                          : "border-slate-200 hover:border-slate-300"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-xs font-medium text-slate-400">
                            {assignment.assignment_id} · {assignment.enumerator_name}
                          </p>
                          <h3 className="mt-1 font-semibold text-slate-900">
                            {assignment.area_name}
                          </h3>
                        </div>
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                            STATUS_BADGE[assignment.status]
                          }`}
                        >
                          {STATUS_LABEL[assignment.status]}
                        </span>
                      </div>

                      <div className="mt-4">
                        <div className="flex justify-between text-xs text-slate-600">
                          <span>
                            {assignment.completed_households} /{" "}
                            {assignment.assigned_households} households
                          </span>
                          <span className="font-semibold">
                            {pct}% (target {assignment.target_completion_pct}%)
                          </span>
                        </div>
                        <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                          <div
                            className="h-full rounded-full bg-slate-900"
                            style={{ width: `${Math.min(pct, 100)}%` }}
                          />
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            </section>

            <section className="h-fit rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="text-lg font-semibold">Submit Field Check-in</h2>
              <p className="mt-1 text-xs text-slate-500">
                Attachments upload directly to S3 via a presigned URL; check-in
                metadata saves to{" "}
                {health?.data_backend === "aws" ? "DynamoDB" : "local store"}.
              </p>

              <form onSubmit={handleCheckInSubmit} className="mt-4 space-y-4">
                <div>
                  <label
                    htmlFor="assignment-select"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Area Name
                  </label>
                  <select
                    id="assignment-select"
                    value={selectedAssignmentId}
                    onChange={(e) => handleAssignmentSelect(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                  >
                    {assignments.map((a) => (
                      <option key={a.assignment_id} value={a.assignment_id}>
                        {a.area_name} ({a.assignment_id})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label
                      htmlFor="completed-households"
                      className="block text-xs font-medium text-slate-700"
                    >
                      Completed Households
                    </label>
                    <input
                      id="completed-households"
                      type="number"
                      min={0}
                      required
                      value={completedHouseholds}
                      onChange={(e) => setCompletedHouseholds(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="assigned-households"
                      className="block text-xs font-medium text-slate-700"
                    >
                      Total Assigned
                    </label>
                    <input
                      id="assigned-households"
                      type="number"
                      min={1}
                      required
                      value={totalAssignedHouseholds}
                      onChange={(e) => setTotalAssignedHouseholds(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                    />
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="checkin-notes"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Field Notes
                  </label>
                  <textarea
                    id="checkin-notes"
                    rows={3}
                    placeholder="e.g., Completed Block C; 10 households rescheduled."
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                  />
                </div>

                <div>
                  <label
                    htmlFor="checkin-attachment"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Photo / Report Attachment (Optional)
                  </label>
                  <input
                    id="checkin-attachment"
                    type="file"
                    accept="image/jpeg,image/png,image/webp,application/pdf,text/plain,text/csv"
                    onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                    className="mt-1 block w-full text-xs text-slate-600 file:mr-3 file:rounded-md file:border file:border-slate-300 file:bg-slate-50 file:px-3 file:py-1.5 file:text-xs file:font-medium hover:file:bg-slate-100"
                  />
                </div>

                {submitError && (
                  <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                    {submitError}
                  </div>
                )}

                {submitMessage && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
                    {submitMessage}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-slate-800 disabled:opacity-50"
                >
                  {submitting ? "Submitting..." : "Submit Check-in"}
                </button>
              </form>
            </section>
          </div>
        )}

        {!loading && !error && role === "supervisor" && summary && (
          <SupervisorDashboard
            summary={summary}
            assignments={assignments}
            checkins={checkins}
            qualityWarnings={qualityWarnings}
          />
        )}
      </main>
    </div>
  );
}
