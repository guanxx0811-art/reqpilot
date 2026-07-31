import type { BrainstormAssistantApi } from './interface';

export class HttpBrainstormAssistantApi implements BrainstormAssistantApi {
  private notImplemented(): never {
    throw new Error(
      'HttpBrainstormAssistantApi not implemented — use createMockBrainstormAssistantApi for Frontend Foundation',
    );
  }

  async listSessions(): Promise<never> {
    this.notImplemented();
  }
  async createTemporarySession(): Promise<never> {
    this.notImplemented();
  }
  async getSession(): Promise<never> {
    this.notImplemented();
  }
  async renameSession(): Promise<never> {
    this.notImplemented();
  }
  async archiveSession(): Promise<never> {
    this.notImplemented();
  }
  async restoreSession(): Promise<never> {
    this.notImplemented();
  }
  async deleteSession(): Promise<never> {
    this.notImplemented();
  }
  async listMessages(): Promise<never> {
    this.notImplemented();
  }
  async sendTurn(): Promise<never> {
    this.notImplemented();
  }
  async cancelRun(): Promise<never> {
    this.notImplemented();
  }
  async retryStructuredExtraction(): Promise<never> {
    this.notImplemented();
  }
  async listConclusions(): Promise<never> {
    this.notImplemented();
  }
  async confirmConclusion(): Promise<never> {
    this.notImplemented();
  }
  async editConclusion(): Promise<never> {
    this.notImplemented();
  }
  async discardConclusion(): Promise<never> {
    this.notImplemented();
  }
  async listRevisions(): Promise<never> {
    this.notImplemented();
  }
  async adoptRevision(): Promise<never> {
    this.notImplemented();
  }
  async rejectRevision(): Promise<never> {
    this.notImplemented();
  }
  async resolveClarification(): Promise<never> {
    this.notImplemented();
  }
  async listContextSelections(): Promise<never> {
    this.notImplemented();
  }
  async addContextSelection(): Promise<never> {
    this.notImplemented();
  }
  async removeContextSelection(): Promise<never> {
    this.notImplemented();
  }
}
