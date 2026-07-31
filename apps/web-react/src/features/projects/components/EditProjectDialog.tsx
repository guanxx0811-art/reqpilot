import { useEffect } from 'react';
import { Modal, Form, Input, Select, App } from 'antd';
import { useForm, Controller } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { createProjectSchema } from '../schemas';
import type { ProjectOverview, CreateProjectInput } from '../schemas';
import { useUpdateProject } from '../hooks';
import { useProjectContext } from '../context';
import { formatValidationErrors } from '@/lib/formatErrors';

interface EditProjectDialogProps {
  project: ProjectOverview;
  open: boolean;
  onClose: () => void;
}

export function EditProjectDialog({ project, open, onClose }: EditProjectDialogProps) {
  const { message } = App.useApp();
  const updateMutation = useUpdateProject();
  const { currentProject, selectProject } = useProjectContext();

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<CreateProjectInput>({
    resolver: zodResolver(createProjectSchema),
    defaultValues: {
      name: project.name,
      description: project.description ?? '',
      goal: project.goal ?? '',
      status: (project.status as CreateProjectInput['status']) ?? 'planning',
      tags: [],
    },
  });

  // Reset form when project changes
  useEffect(() => {
    reset({
      name: project.name,
      description: project.description ?? '',
      goal: project.goal ?? '',
      status: (project.status as CreateProjectInput['status']) ?? 'planning',
      tags: [],
    });
  }, [project, reset]);

  const onSubmit = async (data: CreateProjectInput) => {
    try {
      const updated = await updateMutation.mutateAsync({
        id: project.id,
        fields: data,
      });
      message.success(`项目「${updated.name}」已更新`);
      // If editing the current project, refresh context
      if (currentProject?.id === project.id) {
        selectProject(updated);
      }
      onClose();
    } catch {
      message.error('更新项目失败，请重试');
    }
  };

  const handleClose = () => {
    onClose();
  };

  const validationError = formatValidationErrors(errors);

  return (
    <Modal
      title="编辑项目"
      open={open}
      onCancel={handleClose}
      onOk={handleSubmit(onSubmit)}
      confirmLoading={updateMutation.isPending}
      okText="保存"
      cancelText="取消"
      width={520}
      destroyOnClose
    >
      <Form layout="vertical" style={{ marginTop: 16 }}>
        <Form.Item
          label="项目名称"
          required
          validateStatus={errors.name ? 'error' : ''}
          help={errors.name?.message}
        >
          <Controller
            name="name"
            control={control}
            render={({ field }) => (
              <Input {...field} placeholder="输入项目名称" maxLength={200} />
            )}
          />
        </Form.Item>

        <Form.Item
          label="项目简介"
          required
          validateStatus={errors.description ? 'error' : ''}
          help={errors.description?.message}
        >
          <Controller
            name="description"
            control={control}
            render={({ field }) => (
              <Input.TextArea
                {...field}
                placeholder="一两句话描述项目"
                rows={2}
                maxLength={2000}
              />
            )}
          />
        </Form.Item>

        <Form.Item
          label="项目目标"
          required
          validateStatus={errors.goal ? 'error' : ''}
          help={errors.goal?.message}
        >
          <Controller
            name="goal"
            control={control}
            render={({ field }) => (
              <Input.TextArea
                {...field}
                placeholder="这个项目要达成什么目标？"
                rows={2}
                maxLength={2000}
              />
            )}
          />
        </Form.Item>

        <Form.Item label="项目状态">
          <Controller
            name="status"
            control={control}
            render={({ field }) => (
              <Select
                {...field}
                options={[
                  { value: 'planning', label: '规划中' },
                  { value: 'active', label: '进行中' },
                  { value: 'completed', label: '已完成' },
                  { value: 'archived', label: '已归档' },
                ]}
              />
            )}
          />
        </Form.Item>
      </Form>

      {validationError && (
        <div style={{ color: 'var(--rp-failed)', fontSize: 13, marginTop: 8 }}>
          {validationError}
        </div>
      )}
    </Modal>
  );
}
