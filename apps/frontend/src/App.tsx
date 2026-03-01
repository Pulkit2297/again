import { useMemo, useState } from "react";
import { ScoreChart } from "./components/ScoreChart";

type VerificationResponse = {
  request_id: string;
  truth_score: number;
  confidence: number;
  coverage: number;
  verification_status: "verified" | "uncertain" | "likely_false" | "insufficient_data";
  result_hash: string;
  verification_steps: Array<{
    claim_id: string;
    dataset_id: string;
    dataset_version: string;
    endpoint: string;
    source_category: string;
    matched: boolean;
    confidence: number;
  }>;
  zk_proof: {
    commitment: string;
  };
  onchain: {
    tx_hash: string;
    polygonscan_url: string | null;
  };
};

type AIClaim = {
  subject: string;
  predicate: string;
  object: string;
};

type AIVerificationResult = {
  raw_claim: AIClaim;
  normalized_claim: {
    id: string;
    subject: string;
    metric: string;
    value: string | number | boolean;
    year: number | null;
    claim_key: string;
  };
  status: "verified" | "likely_false" | "insufficient_data";
  claim_score: number;
  observed_sources: number;
  steps: Array<{
    dataset_id: string;
    dataset_version: string;
    source_category: string;
    matched: boolean;
    confidence: number;
  }>;
};

type AIVerifyResponse = {
  request_id: string;
  ai_answer: string;
  extracted_claims: AIClaim[];
  verification_results: AIVerificationResult[];
  ai_trust_score: number;
  truth_score: number;
  confidence: number;
  coverage: number;
  verification_status: "verified" | "uncertain" | "likely_false" | "insufficient_data";
  zk_proof: {
    commitment: string;
  } | null;
  onchain: {
    tx_hash: string;
    polygonscan_url: string | null;
  } | null;
};

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8080";

type Tab = "claim" | "ai";

export default function App() {
  const [activeTab, setActiveTab] = useState<Tab>("claim");

  const [claimText, setClaimText] = useState("Earth orbits sun is true.");
  const [result, setResult] = useState<VerificationResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>("");

  const [question, setQuestion] = useState("What is India's GDP in 2023 and does Earth orbit the Sun?");
  const [aiResult, setAiResult] = useState<AIVerifyResponse | null>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState("");

  const statusLabel = useMemo(() => {
    if (!result) return "Awaiting Submission";
    if (result.verification_status === "verified") return "Verified";
    if (result.verification_status === "uncertain") return "Uncertain";
    if (result.verification_status === "insufficient_data") return "Insufficient Data";
    return "Likely False";
  }, [result]);

  async function submitClaim() {
    setLoading(true);
    setError("");
    setResult(null);

    try {
      const res = await fetch(`${API_BASE}/api/v1/verify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ claim_text: claimText })
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.error ?? "Request failed");
      setResult(body);
    } catch (err: any) {
      setError(err.message ?? "Verification failed");
    } finally {
      setLoading(false);
    }
  }

  async function generateAndVerify() {
    setAiLoading(true);
    setAiError("");
    setAiResult(null);

    try {
      const res = await fetch(`${API_BASE}/api/ai-verify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question })
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.error ?? "AI verification failed");
      setAiResult(body);
    } catch (err: any) {
      setAiError(err.message ?? "AI verification failed");
    } finally {
      setAiLoading(false);
    }
  }

  return (
    <main className="shell">
      <header className="hero">
        <h1>Deterministic Fact Verification Protocol</h1>
        <p>Option B architecture: AI-assisted extraction, deterministic dataset scoring, zk integrity proof, on-chain attestation.</p>
      </header>

      <section className="tabs">
        <button className={activeTab === "claim" ? "tab active" : "tab"} onClick={() => setActiveTab("claim")}>
          Claim Submission
        </button>
        <button className={activeTab === "ai" ? "tab active" : "tab"} onClick={() => setActiveTab("ai")}>
          AI Fact Analysis
        </button>
      </section>

      {activeTab === "claim" ? (
        <section className="grid">
          <article className="panel">
            <h3>Claim Submission</h3>
            <textarea value={claimText} onChange={(e) => setClaimText(e.target.value)} rows={6} />
            <button disabled={loading} onClick={submitClaim}>
              {loading ? "Verifying..." : "Submit Claim"}
            </button>
            {error && <p className="error">{error}</p>}
          </article>

          <article className="panel">
            <h3>Verification Progress</h3>
            <p className="badge">{loading ? "Running deterministic pipeline" : "Idle"}</p>
            <p>1. Structured claim extraction</p>
            <p>2. Multi-dataset query and normalization</p>
            <p>3. Deterministic scoring</p>
            <p>4. zk-proof generation</p>
            <p>5. On-chain attestation</p>
          </article>

          <article className="panel">
            <h3>On-Chain Verification Badge</h3>
            <p className="badge">{statusLabel}</p>
            <p>Truth Score: {result ? result.truth_score.toFixed(4) : "N/A"}</p>
            <p>Confidence: {result ? result.confidence.toFixed(4) : "N/A"}</p>
            <p>Coverage: {result ? result.coverage.toFixed(4) : "N/A"}</p>
            <p>zk Commitment: {result?.zk_proof?.commitment?.slice(0, 16) ?? "N/A"}...</p>
            <p>
              On-chain:{" "}
              {result?.onchain?.polygonscan_url ? (
                <a href={result.onchain.polygonscan_url} target="_blank" rel="noreferrer">
                  Verified on Polygonscan
                </a>
              ) : (
                result?.onchain?.tx_hash ?? "Not Submitted"
              )}
            </p>
          </article>

          <ScoreChart score={result?.truth_score ?? 0} />

          <article className="panel">
            <h3>Dataset Comparison</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Dataset</th>
                    <th>Version</th>
                    <th>Type</th>
                    <th>Matched</th>
                    <th>Confidence</th>
                  </tr>
                </thead>
                <tbody>
                  {(result?.verification_steps ?? []).slice(0, 12).map((step, idx) => (
                    <tr key={`${step.claim_id}_${idx}`}>
                      <td>{step.dataset_id}</td>
                      <td>{step.dataset_version}</td>
                      <td>{step.source_category}</td>
                      <td>{step.matched ? "Yes" : "No"}</td>
                      <td>{step.confidence.toFixed(3)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </article>

          <article className="panel">
            <h3>Proof Status</h3>
            <p>Result Hash: {result?.result_hash ?? "N/A"}</p>
            <p>zk Proof Status: {result ? "Generated and verified for submission" : "Pending"}</p>
          </article>
        </section>
      ) : (
        <section className="grid">
          <article className="panel">
            <h3>Ask AI a Factual Question</h3>
            <textarea value={question} onChange={(e) => setQuestion(e.target.value)} rows={6} />
            <button disabled={aiLoading} onClick={generateAndVerify}>
              {aiLoading ? "Generating + Verifying..." : "Generate & Verify"}
            </button>
            {aiError && <p className="error">{aiError}</p>}
          </article>

          <article className="panel">
            <h3>AI Generated Answer</h3>
            <p>{aiResult?.ai_answer ?? "No answer yet."}</p>
          </article>

          <article className="panel">
            <h3>AI Trust Score</h3>
            <p className="badge">{aiResult ? aiResult.ai_trust_score.toFixed(4) : "N/A"}</p>
            <p>Deterministic Truth Score: {aiResult ? aiResult.truth_score.toFixed(4) : "N/A"}</p>
            <p>Confidence: {aiResult ? aiResult.confidence.toFixed(4) : "N/A"}</p>
            <p>Coverage: {aiResult ? aiResult.coverage.toFixed(4) : "N/A"}</p>
            <p>Verification Status: {aiResult?.verification_status ?? "Pending"}</p>
            <p>
              On-chain:{" "}
              {aiResult?.onchain?.polygonscan_url ? (
                <a href={aiResult.onchain.polygonscan_url} target="_blank" rel="noreferrer">
                  Verified on Polygonscan
                </a>
              ) : (
                aiResult?.onchain?.tx_hash ?? "Not Submitted"
              )}
            </p>
          </article>

          <article className="panel">
            <h3>Extracted Claims (JSON)</h3>
            <pre className="json-block">{JSON.stringify(aiResult?.extracted_claims ?? [], null, 2)}</pre>
          </article>

          <article className="panel wide">
            <h3>Verification Results Per Claim</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Subject</th>
                    <th>Predicate</th>
                    <th>Object</th>
                    <th>Status</th>
                    <th>Score</th>
                    <th>Sources</th>
                  </tr>
                </thead>
                <tbody>
                  {(aiResult?.verification_results ?? []).map((item, idx) => (
                    <tr key={`${item.normalized_claim.id}_${idx}`}>
                      <td>{item.raw_claim?.subject ?? "-"}</td>
                      <td>{item.raw_claim?.predicate ?? "-"}</td>
                      <td>{item.raw_claim?.object ?? "-"}</td>
                      <td>{item.status}</td>
                      <td>{item.claim_score.toFixed(4)}</td>
                      <td>{item.observed_sources}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </article>

          <article className="panel">
            <h3>zk Proof Status</h3>
            <p>Commitment: {aiResult?.zk_proof?.commitment?.slice(0, 16) ?? "N/A"}...</p>
            <p>Status: {aiResult ? "Generated and submitted" : "Pending"}</p>
          </article>

          <ScoreChart score={aiResult?.ai_trust_score ?? 0} />
        </section>
      )}
    </main>
  );
}
