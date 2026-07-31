import { describe, it, expect } from 'vitest';
import { createMockUserStoryAssistantApi } from '@/features/ai-assistant/api/story-mock';
import { StoryApiError } from '@/features/ai-assistant/api/story-errors';

describe('Mock Story adapter (Task 1)', () => {
  const SID = '10000000-0000-4000-a000-000000000001';

  it('returns readiness ready for any session by default', async () => {
    const api = createMockUserStoryAssistantApi('empty');
    const r = await api.getGenerationReadiness(SID);
    expect(r.status).toBe('ready');
  });

  it('returns partial readiness', async () => {
    const api = createMockUserStoryAssistantApi('partial');
    const r = await api.getGenerationReadiness(SID);
    expect(r.status).toBe('partial');
    expect(r.clarificationCount).toBe(1);
  });

  it('returns insufficient readiness', async () => {
    const api = createMockUserStoryAssistantApi('insufficient');
    const r = await api.getGenerationReadiness(SID);
    expect(r.status).toBe('insufficient');
    expect(r.blockingReasons.length).toBeGreaterThan(0);
  });

  it('generate throws on insufficient', async () => {
    const api = createMockUserStoryAssistantApi('insufficient');
    await expect(api.generateStories(SID)).rejects.toThrow(StoryApiError);
  });

  it('generate requires acknowledgment for partial', async () => {
    const api = createMockUserStoryAssistantApi('partial');
    await expect(api.generateStories(SID)).rejects.toThrow(StoryApiError);
    // Should succeed with acknowledgment
    const batch = await api.generateStories(SID, { acknowledgePartial: true });
    expect(batch.status).toBe('completed');
    expect(batch.storyCount).toBe(2);
  });

  it('generate creates stories', async () => {
    const api = createMockUserStoryAssistantApi('ready');
    const batch = await api.generateStories(SID);
    expect(batch.status).toBe('completed');
    const stories = await api.listStories(SID);
    expect(stories.length).toBe(2);
  });

  it('lists stories from fixture', async () => {
    const api = createMockUserStoryAssistantApi('with-stories');
    const stories = await api.listStories(SID);
    expect(stories.length).toBe(3);
  });

  it('gets story detail', async () => {
    const api = createMockUserStoryAssistantApi('with-stories');
    const stories = await api.listStories(SID);
    const story = await api.getStory(stories[0].id);
    expect(story.title).toBeDefined();
    expect(story.adoptedVersionId).toBeDefined();
  });

  it('lists story versions', async () => {
    const api = createMockUserStoryAssistantApi('with-stories');
    const stories = await api.listStories(SID);
    const versions = await api.listStoryVersions(stories[0].id);
    expect(versions.length).toBe(3);
  });

  it('adopts a version', async () => {
    const api = createMockUserStoryAssistantApi('with-stories');
    const stories = await api.listStories(SID);
    const story = await api.getStory(stories[0].id);
    const versions = await api.listStoryVersions(stories[0].id);
    const nonAdopted = versions.find((v) => !v.isAdopted)!;
    const updated = await api.adoptStoryVersion(stories[0].id, nonAdopted.id, story.rowVersion);
    expect(updated.adoptedVersionId).toBe(nonAdopted.id);
  });

  it('confirms a story', async () => {
    const api = createMockUserStoryAssistantApi('with-stories');
    const stories = await api.listStories(SID);
    const story = await api.getStory(stories[0].id);
    const confirmed = await api.confirmStory(stories[0].id, story.rowVersion);
    expect(confirmed.status).toBe('confirmed');
  });

  it('discards a story', async () => {
    const api = createMockUserStoryAssistantApi('with-stories');
    const stories = await api.listStories(SID);
    const story = await api.getStory(stories[0].id);
    await api.discardStory(stories[0].id, story.rowVersion);
    await expect(api.getStory(stories[0].id)).rejects.toThrow(StoryApiError);
  });

  it('throws conflict on row version mismatch', async () => {
    const api = createMockUserStoryAssistantApi('conflict');
    const stories = await api.listStories(SID);
    await expect(
      api.confirmStory(stories[0].id, 99),
    ).rejects.toThrow(StoryApiError);
  });

  it('edits a story and creates new version', async () => {
    const api = createMockUserStoryAssistantApi('with-stories');
    const stories = await api.listStories(SID);
    const story = await api.getStory(stories[0].id);
    const updated = await api.editStory(stories[0].id, {
      title: '更新后的标题',
      description: '新描述',
      acceptanceCriteria: ['条件1', '条件2'],
      adoptAfterSave: true,
    }, story.rowVersion);
    expect(updated.title).toBe('更新后的标题');
    expect(updated.adoptedVersionNumber).toBe(4); // was 3, now 4
    // Version count increased
    const versions = await api.listStoryVersions(stories[0].id);
    expect(versions.length).toBe(4);
  });
});

describe('Story component interactions (Task 5)', () => {
  it('edit with adopt flag creates version and updates', async () => {
    const { createMockUserStoryAssistantApi } = await import(
      '@/features/ai-assistant/api/story-mock'
    );
    const api = createMockUserStoryAssistantApi('with-stories');
    const SID = '10000000-0000-4000-a000-000000000001';
    const stories = await api.listStories(SID);
    const story = await api.getStory(stories[0].id);
    const updated = await api.editStory(stories[0].id, {
      title: 'Changed Title',
      adoptAfterSave: false,
    }, story.rowVersion);
    expect(updated.title).toBe('Changed Title');
    expect(updated.adoptedVersionId).toBe(story.adoptedVersionId);
    const versions = await api.listStoryVersions(stories[0].id);
    expect(versions.length).toBeGreaterThan(3);
  });

  it('compare versions returns diffs', async () => {
    const { createMockUserStoryAssistantApi } = await import(
      '@/features/ai-assistant/api/story-mock'
    );
    const api = createMockUserStoryAssistantApi('with-stories');
    const SID = '10000000-0000-4000-a000-000000000001';
    const stories = await api.listStories(SID);
    const versions = await api.listStoryVersions(stories[0].id);
    const diffs = await api.compareStoryVersions(
      stories[0].id,
      versions[0].id,
      versions[1].id,
    );
    expect(diffs.length).toBeGreaterThan(0);
    expect(diffs.some((d) => d.changeType === 'added')).toBeTruthy();
  });
});
