import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

type ScoreChartProps = {
  score: number;
};

export function ScoreChart({ score }: ScoreChartProps) {
  const data = [
    { step: "Extract", value: Math.max(0.1, score * 0.4) },
    { step: "Verify", value: Math.max(0.2, score * 0.75) },
    { step: "Finalize", value: score }
  ];

  return (
    <div className="panel">
      <h3>Truth Score Trend</h3>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={data}>
          <XAxis dataKey="step" stroke="#9bc4c9" />
          <YAxis domain={[0, 1]} stroke="#9bc4c9" />
          <Tooltip />
          <Line type="monotone" dataKey="value" stroke="#3dd0b4" strokeWidth={3} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
