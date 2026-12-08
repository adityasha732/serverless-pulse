import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { Line } from 'react-chartjs-2';
import { Chart as ChartJS, CategoryScale, LinearScale, PointElement, LineElement, Title, Tooltip, Legend } from 'chart.js';

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Title, Tooltip, Legend);

const API_BASE = 'http://127.0.0.1:5000';

export default function App() {
  const [data, setData] = useState(null);

  useEffect(() => {
    const load = async () => {
      const res = await axios.get(`${API_BASE}/api/analytics/overview`);
      setData(res.data);
    };
    load();
    const id = setInterval(load, 1500);
    return () => clearInterval(id);
  }, []);

  if (!data) return <div style={{ padding: 24 }}>Loading ServerlessPulse Control Plane...</div>;

  const chartData = {
    labels: data.series.actual.map((_, idx) => `T-${data.series.actual.length - idx}m`),
    datasets: [
      { label: 'Actual Invocations (RPM)', data: data.series.actual, borderColor: '#111', tension: 0.25 },
      { label: 'Hybrid Forecast (RPM)', data: data.series.predicted, borderColor: '#666', borderDash: [5, 5], tension: 0.25 },
    ],
  };

  return (
    <div style={{ fontFamily: 'sans-serif', padding: 24, background: '#f5f7fa', minHeight: '100vh' }}>
      <h1>ServerlessPulse Control Plane</h1>
      <p>Workload-Aware Predictive Auto-Scaling &amp; Cost-Utility Optimization</p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 16, marginBottom: 24 }}>
        <div style={{ background: '#fff', padding: 16, borderRadius: 8 }}><h4>Total Invocations</h4><h2>{data.total_invocations}</h2></div>
        <div style={{ background: '#fff', padding: 16, borderRadius: 8 }}><h4>Cold-Start Rate</h4><h2>{data.cold_start_rate}%</h2></div>
        <div style={{ background: '#fff', padding: 16, borderRadius: 8 }}><h4>SLA Violation Rate</h4><h2>{data.sla_violation_rate}%</h2></div>
        <div style={{ background: '#fff', padding: 16, borderRadius: 8 }}><h4>Cumulative Cost</h4><h2>${data.total_cost_usd}</h2></div>
      </div>
      <div style={{ background: '#fff', padding: 20, borderRadius: 8, marginBottom: 24 }}>
        <h3>Live Telemetry vs. Predicted Workload</h3>
        <Line data={chartData} />
      </div>
    </div>
  );
}
