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
          <h1>The view could not be rendered.</h1>
          <p role="alert" className="missing">{this.state.error}</p>
          <p className="note">Your loaded files are retained. Closing or restarting keeps a copy in the history folder.</p>
          <div className="actions">
            <button className="primary" onClick={this.after()}>Reload</button>
            <button onClick={this.after(api.closePlan)}>Close plan</button>
            <button onClick={this.after(api.resetWorkspace)}>Start again</button>
          </div>
        </div>
      </div>
    );
  }
}
