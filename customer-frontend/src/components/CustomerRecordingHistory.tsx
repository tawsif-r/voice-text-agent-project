import { useEffect, useState } from "react";
import "./CustomerRecordingHistory.css";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

interface CustomerRecording {
  timestamp: string;
  recording_id: string;
  customer_id?: string | null;
  duration_seconds?: number;
  language?: string;
  transcript?: string;
  transcription_status?: string;
}

interface Props {
  refreshKey: number;
}

function CustomerRecordingHistory({ refreshKey }: Props) {
  const [recordings, setRecordings] = useState<CustomerRecording[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const fetchRecordings = async () => {
      try {
        setLoading(true);
        setError("");

        const response = await fetch(`${API_BASE_URL}/recordings`);

        if (!response.ok) {
          throw new Error("Could not load recording history.");
        }

        const data: CustomerRecording[] = await response.json();

        const sortedRecordings = [...data].sort(
          (a, b) =>
            new Date(b.timestamp).getTime() -
            new Date(a.timestamp).getTime()
        );

        setRecordings(sortedRecordings);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load recording history."
        );
      } finally {
        setLoading(false);
      }
    };

    void fetchRecordings();
  }, [refreshKey]);

  const formatDateTime = (timestamp: string) => {
    return new Intl.DateTimeFormat("en-GB", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
      timeZone: "Asia/Dhaka",
    }).format(new Date(timestamp));
  };

  const formatDuration = (seconds?: number) => {
    if (seconds === undefined || seconds === null) {
      return "—";
    }

    const minutes = Math.floor(seconds / 60);
    const remainingSeconds = seconds % 60;

    return `${String(minutes).padStart(2, "0")}:${String(
      remainingSeconds
    ).padStart(2, "0")}`;
  };

  return (
    <section className="customer-recording-history">
      <div className="customer-history-header">
        <span>RECORDINGS</span>
        <h2>Customer Recording History</h2>
        <p>View and play your saved recordings.</p>
      </div>

      {loading && (
        <p className="customer-history-message">
          Loading recording history...
        </p>
      )}

      {error && (
        <p className="customer-history-error">{error}</p>
      )}

      {!loading && !error && recordings.length === 0 && (
        <p className="customer-history-message">
          No recordings found.
        </p>
      )}

      {!loading && !error && recordings.length > 0 && (
        <div className="customer-history-table-wrapper">
          <table className="customer-history-table">
            <thead>
              <tr>
                <th>Date &amp; Time</th>
                <th>Customer ID</th>
                <th>Recording ID</th>
                <th>Duration</th>
                <th>Language</th>
                <th>Transcript</th>
                <th>Play</th>
              </tr>
            </thead>

            <tbody>
              {recordings.map((recording) => (
                <tr key={recording.recording_id}>
                  <td>
                    {formatDateTime(recording.timestamp)}
                  </td>

                  <td>
                    {recording.customer_id || "—"}
                  </td>

                  <td className="customer-recording-id">
                    {recording.recording_id}
                  </td>

                  <td>
                    {formatDuration(recording.duration_seconds)}
                  </td>

                  <td>
                    {recording.language || "Unknown"}
                  </td>

                  <td className="customer-transcript-cell">
                    {recording.transcript || "—"}
                  </td>

                  <td>
                    <audio
                      className="customer-history-audio"
                      controls
                      preload="none"
                      src={`${API_BASE_URL}/recordings/${encodeURIComponent(
                        recording.recording_id
                      )}/audio`}
                    >
                      Your browser does not support audio playback.
                    </audio>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default CustomerRecordingHistory;
