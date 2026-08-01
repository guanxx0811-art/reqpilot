import { useState, useEffect } from 'react';
import { Drawer, Input, Select, Button, Checkbox, Space, message } from 'antd';
import { PlusOutlined, DeleteOutlined, InfoCircleOutlined } from '@ant-design/icons';
import { useStoryVersions, useEditStory } from '../story-hooks';
import { StoryApiError } from '../api/story-errors';
import { AssistantStatusBanner } from './AssistantStatusBanner';
import type { StoryEditInput } from '../api/story-interface';

interface StoryEditDrawerProps {
  open: boolean;
  storyId: string;
  storyTitle: string;
  storyRowVersion: number;
  onClose: () => void;
}

const PRIORITY_OPTIONS = [
  { value: 'critical', label: '严重' },
  { value: 'high', label: '高' },
  { value: 'medium', label: '中' },
  { value: 'low', label: '低' },
];

function useListField(initial: string[]) {
  const [items, setItems] = useState<string[]>(initial);
  const add = () => setItems([...items, '']);
  const remove = (i: number) => setItems(items.filter((_, idx) => idx !== i));
  const update = (i: number, v: string) => {
    const next = [...items];
    next[i] = v;
    setItems(next);
  };
  const reset = (vals: string[]) => setItems(vals);
  return { items, add, remove, update, reset };
}

export function StoryEditDrawer({
  open,
  storyId,
  storyTitle,
  storyRowVersion,
  onClose,
}: StoryEditDrawerProps) {
  const { data: versions } = useStoryVersions(storyId);
  const editMutation = useEditStory();

  const [title, setTitle] = useState('');
  const [userRole, setUserRole] = useState('');
  const [goal, setGoal] = useState('');
  const [businessValue, setBusinessValue] = useState('');
  const [description, setDescription] = useState('');
  const [priority, setPriority] = useState<string>('medium');
  const [adoptAfterSave, setAdoptAfterSave] = useState(false);

  const ac = useListField([]);
  const rules = useListField([]);
  const assumptions = useListField([]);
  const deps = useListField([]);
  const risks = useListField([]);

  const [conflictMsg, setConflictMsg] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);

  // Pre-fill from current adopted version
  useEffect(() => {
    if (open && versions) {
      const adopted = versions.find((v) => v.isAdopted);
      if (adopted) {
        setTitle(adopted.title);
        setUserRole(adopted.userRole ?? '');
        setGoal(adopted.goal ?? '');
        setBusinessValue(adopted.businessValue ?? '');
        setDescription(adopted.description ?? '');
        setPriority(adopted.priority ?? 'medium');
        ac.reset(adopted.acceptanceCriteria);
        rules.reset(adopted.businessRules);
        assumptions.reset(adopted.assumptions);
        deps.reset(adopted.dependencies);
        risks.reset(adopted.risks);
      } else {
        setTitle(storyTitle);
      }
      setDirty(false);
      setConflictMsg(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, versions, storyTitle]);

  // Track dirtiness
  useEffect(() => {
    setDirty(true);
  }, [title, userRole, goal, businessValue, description, priority]);

  const buildData = (): StoryEditInput => ({
    title,
    userRole: userRole || undefined,
    goal: goal || undefined,
    businessValue: businessValue || undefined,
    description: description || undefined,
    acceptanceCriteria: ac.items.filter(Boolean),
    businessRules: rules.items.filter(Boolean),
    assumptions: assumptions.items.filter(Boolean),
    dependencies: deps.items.filter(Boolean),
    risks: risks.items.filter(Boolean),
    priority,
    adoptAfterSave,
  });

  const handleSave = async () => {
    if (!title.trim()) {
      message.error('标题不能为空');
      return;
    }
    try {
      await editMutation.mutateAsync({
        storyId,
        data: buildData(),
        expectedRowVersion: storyRowVersion,
      });
      setDirty(false);
      message.success(adoptAfterSave ? '已保存并采用新版本' : '已保存，新版本已创建');
      onClose();
    } catch (e) {
      if (e instanceof StoryApiError && e.code === 'STORY_ROW_VERSION_CONFLICT') {
        setConflictMsg(e.message);
      } else {
        message.error(e instanceof Error ? e.message : '保存失败');
      }
    }
  };

  const handleClose = () => {
    if (dirty) {
      message.info('已放弃未保存的修改');
    }
    onClose();
  };

  return (
    <Drawer
      title="编辑并创建新版本"
      open={open}
      onClose={handleClose}
      width={640}
      extra={
        <Space>
          <Button onClick={handleClose}>取消</Button>
          <Button type="primary" onClick={handleSave} loading={editMutation.isPending}>
            保存
          </Button>
        </Space>
      }
    >
      {conflictMsg && <AssistantStatusBanner type="conflict" message={conflictMsg} />}

      <div style={{ padding: '0 0 16px', fontSize: 12, color: 'var(--rp-secondary)' }}>
        <InfoCircleOutlined style={{ marginRight: 4 }} />
        保存后会创建新版本（v{(versions?.length ?? 0) + 1}），不会覆盖当前版本
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div>
          <label style={labelStyle}>标题 *</label>
          <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Story 标题" />
        </div>
        <div>
          <label style={labelStyle}>用户角色</label>
          <Input value={userRole} onChange={(e) => setUserRole(e.target.value)} placeholder="例如：普通用户" />
        </div>
        <div>
          <label style={labelStyle}>目标</label>
          <Input value={goal} onChange={(e) => setGoal(e.target.value)} placeholder="例如：安全登录系统" />
        </div>
        <div>
          <label style={labelStyle}>业务价值</label>
          <Input.TextArea value={businessValue} onChange={(e) => setBusinessValue(e.target.value)} rows={2} placeholder="描述业务价值" />
        </div>
        <div>
          <label style={labelStyle}>描述</label>
          <Input.TextArea value={description} onChange={(e) => setDescription(e.target.value)} rows={3} placeholder="详细描述" />
        </div>
        <div>
          <label style={labelStyle}>优先级</label>
          <Select value={priority} onChange={setPriority} options={PRIORITY_OPTIONS} style={{ width: 150 }} />
        </div>

        <ListEditor label="验收标准" {...ac} />
        <ListEditor label="业务规则" {...rules} />
        <ListEditor label="假设" {...assumptions} />
        <ListEditor label="依赖" {...deps} />
        <ListEditor label="风险" {...risks} />

        <Checkbox checked={adoptAfterSave} onChange={(e) => setAdoptAfterSave(e.target.checked)}>
          保存后立即采用此版本
        </Checkbox>
      </div>
    </Drawer>
  );
}

const labelStyle: React.CSSProperties = {
  display: 'block',
  fontSize: 13,
  fontWeight: 500,
  color: 'var(--rp-title)',
  marginBottom: 4,
};

interface ListEditorProps {
  label: string;
  items: string[];
  add: () => void;
  remove: (i: number) => void;
  update: (i: number, v: string) => void;
}

function ListEditor({ label, items, add, remove, update }: ListEditorProps) {
  return (
    <div>
      <label style={labelStyle}>{label}</label>
      {items.map((item, i) => (
        <div key={i} style={{ display: 'flex', gap: 4, marginBottom: 4 }}>
          <Input
            value={item}
            onChange={(e) => update(i, e.target.value)}
            placeholder={`${label} ${i + 1}`}
            size="small"
          />
          <Button size="small" icon={<DeleteOutlined />} onClick={() => remove(i)} danger type="text" />
        </div>
      ))}
      <Button size="small" icon={<PlusOutlined />} onClick={add} type="dashed" block>
        添加
      </Button>
    </div>
  );
}
