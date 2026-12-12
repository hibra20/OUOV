/** Shown instead of the program when it does not accept this page: nothing here would work. */
export function SessionLost({ reason }: { reason: string }) {
  return (
    <div className="welcome">
      <div className="hero session-lost" role="alert">
        <h1>No connection to the session.</h1>
        <p className="lead">{reason}</p>
        <ol>
          <li>In the GridHorizon terminal or window, press <b>Ctrl+C</b> or close the application.</li>
          <li>Restart GridHorizon (using the shortcut or <code>./start.sh</code>).</li>
          <li>Use the page that opens. Old tabs and bookmarks are no longer valid.</li>
        </ol>
        <p className="note">Your loaded data is retained. No file was validated or modified.</p>
        <div className="actions"><button className="primary" onClick={() => window.location.reload()}>Reload page</button></div>
      </div>
    </div>
  );
}
