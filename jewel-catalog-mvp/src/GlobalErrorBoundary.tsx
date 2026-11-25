import { Component, type ReactNode } from 'react'
import { RecoveryPage } from './RecoveryPage'
import { redirectToSafety } from './errorRecovery'

export class GlobalErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  componentDidCatch() { redirectToSafety() }
  render() { return this.state.failed ? <RecoveryPage /> : this.props.children }
}
