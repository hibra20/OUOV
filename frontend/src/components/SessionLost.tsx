/** Shown instead of the program when it does not accept this page: nothing here would work. */
export function SessionLost({ reason }: { reason: string }) {
  return (
    <div className="welcome">
      <div className="hero session-lost" role="alert">
        <h1>Keine Verbindung zur Sitzung.</h1>
        <p className="lead">{reason}</p>
        <ol>
          <li>Im Terminal bzw. Fenster von GridHorizon <b>Strg+C</b> drücken oder das Programm schließen.</li>
          <li>GridHorizon neu starten (Verknüpfung bzw. <code>./start.sh</code>).</li>
          <li>Die Seite verwenden, die sich dabei öffnet. Alte Tabs und Lesezeichen gelten nicht mehr.</li>
        </ol>
        <p className="note">Deine geladenen Daten bleiben gespeichert. Es wurde keine Datei geprüft oder verändert.</p>
        <div className="actions"><button className="primary" onClick={() => window.location.reload()}>Seite neu laden</button></div>
      </div>
    </div>
  );
}
