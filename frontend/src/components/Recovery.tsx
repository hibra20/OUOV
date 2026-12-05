import { Component, type ReactNode } from 'react';
import { api } from '../api';

interface Props {
  children: ReactNode;
  reload?: () => void;
}

/** If a map or plan makes the drawing fail, the way to close it has to stay. */
export class Recovery extends Component<Props, { error: string | null }> {
  state: { error: string | null } = { error: null };

  static getDerivedStateFromError(error: unknown) {
    return { error: error instanceof Error ? error.message : String(error) };
  }

  private after = (task?: () => Promise<void>) => async () => {
    try {
      await task?.();
    } catch (error) {
      this.setState({ error: error instanceof Error ? error.message : String(error) });
      return;
    }
    (this.props.reload ?? (() => window.location.reload()))();
  };

  render() {
    if (this.state.error === null) return this.props.children;
    return (
      <div className="welcome">
        <div className="hero">
          <h1>Die Ansicht konnte nicht gezeichnet werden.</h1>
          <p role="alert" className="missing">{this.state.error}</p>
          <p className="note">Deine geladenen Dateien bleiben erhalten. Beim Schließen oder Neubeginnen bleibt eine Kopie im Ordner history.</p>
          <div className="actions">
            <button className="primary" onClick={this.after()}>Neu laden</button>
            <button onClick={this.after(api.closePlan)}>Plan schließen</button>
            <button onClick={this.after(api.resetWorkspace)}>Neu beginnen</button>
          </div>
        </div>
      </div>
    );
  }
}
