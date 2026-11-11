import React, { useState } from 'react';
import { AlertEvent } from './types';

export default function App() {
  const [alerts] = useState<AlertEvent[]>([]);
  const [selectedFilter, setSelectedFilter] = useState<string>('all');

  return (
    <div style={{ fontFamily: 'sans-serif', padding: '2rem' }}>
      <h1>Vidéosurveillance de Parking — Dashboard</h1>
      <p>Supervision en temps réel des alertes de vol et de violence.</p>

      <div style={{ display: 'flex', gap: '1rem', marginBottom: '1.5rem' }}>
        <button onClick={() => setSelectedFilter('all')}>Toutes</button>
        <button onClick={() => setSelectedFilter('violence')}>Violence</button>
        <button onClick={() => setSelectedFilter('loitering')}>Rôdeur</button>
        <button onClick={() => setSelectedFilter('intrusion')}>Intrusion</button>
        <button onClick={() => setSelectedFilter('vehicle_theft')}>Vol véhicule</button>
      </div>

      <div style={{ border: '1px solid #ccc', borderRadius: '8px', padding: '1rem' }}>
        <h2>Alertes récentes ({selectedFilter})</h2>
        {alerts.length === 0 ? (
          <p style={{ color: '#666' }}>Aucune alerte enregistrée pour le moment.</p>
        ) : (
          <ul>
            {alerts.map((a) => (
              <li key={a.event_id}>
                <strong>[{a.severity.toUpperCase()}]</strong> {a.event_type} — Score: {a.score} ({a.zone})
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

