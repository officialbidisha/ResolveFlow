import type { Diagnosis } from "../types";

export function DiagnosisCard({ diagnosis }: { diagnosis: Diagnosis }) {
  return (
    <section className="card" aria-labelledby="diagnosis-title">
      <div className="card-head">
        <h2 id="diagnosis-title">Diagnosis</h2>
        <span className={`tag severity-${diagnosis.severity}`}>Severity: {diagnosis.severity}</span>
      </div>
      <p className="root-cause">{diagnosis.root_cause}</p>
      {diagnosis.recommended_next_steps.length > 0 && (
        <>
          <h3>Recommended next steps</h3>
          <ul>
            {diagnosis.recommended_next_steps.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ul>
        </>
      )}
      {diagnosis.missing_info.length > 0 && (
        <>
          <h3>Missing information</h3>
          <ul>
            {diagnosis.missing_info.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        </>
      )}
      <h3>Sources cited</h3>
      {diagnosis.citations.length > 0 ? (
        <ul className="citations">
          {diagnosis.citations.map((id, i) => (
            <li key={i} className="mono">
              {id}
            </li>
          ))}
        </ul>
      ) : (
        <p className="dim">None. The diagnosis is not backed by any indexed material.</p>
      )}
    </section>
  );
}
