import { Component, type ReactNode } from "react";
import { Button } from "../ui/controls";
import { Notice } from "../ui/feedback";

/** Keeps a fault in one page from blanking the app. Navigation and unsent work stay available. */
export class PageBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="page">
        <header className="page-head"><div><h1>This page stopped working</h1></div></header>
        <Notice tone="danger" action={<Button size="sm" onClick={() => this.setState({ failed: false })}>Open it again</Button>}>
          Something went wrong while showing it. Your project and conversations aren't affected, and the other pages still work.
        </Notice>
      </div>
    );
  }
}
