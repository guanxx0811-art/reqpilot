import { Modal, Form, Input, App } from 'antd';
import { useForm, Controller } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { createWorkOrderSchema } from '../schemas';
import type { CreateWorkOrderInput } from '../schemas';
import { useCreateWorkOrder } from '../hooks';
import { formatValidationErrors } from '@/lib/formatErrors';

interface CreateWorkOrderDialogProps {
  projectId: string;
  open: boolean;
  onClose: () => void;
  onCreated: (id: string) => void;
}

export function CreateWorkOrderDialog({
  projectId,
  open,
  onClose,
  onCreated,
}: CreateWorkOrderDialogProps) {
  const { message } = App.useApp();
  const createMutation = useCreateWorkOrder(projectId);

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<CreateWorkOrderInput>({
    resolver: zodResolver(createWorkOrderSchema),
    defaultValues: {
      name: '',
      original_requirement: '',
      user_business_version: '',
      background: '',
      ai_review_goal: '',
    },
  });

  const onSubmit = async (data: CreateWorkOrderInput) => {
    try {
      const wo = await createMutation.mutateAsync(data);
      message.success(`工作单「${wo.name}」创建成功`);
      reset();
      onClose();
      onCreated(wo.id);
    } catch {
      message.error('创建工作单失败，请重试');
    }
  };

  const validationError = formatValidationErrors(errors);

  return (
    <Modal
      title="新建需求工作单"
      open={open}
      onCancel={() => { reset(); onClose(); }}
      onOk={handleSubmit(onSubmit)}
      confirmLoading={createMutation.isPending}
      okText="创建"
      cancelText="取消"
      width={600}
      destroyOnClose
    >
      <Form layout="vertical" style={{ marginTop: 16 }}>
        <Form.Item
          label="工作单名称"
          required
          validateStatus={errors.name ? 'error' : ''}
          help={errors.name?.message}
        >
          <Controller
            name="name"
            control={control}
            render={({ field }) => (
              <Input {...field} placeholder="输入工作单名称" maxLength={200} />
            )}
          />
        </Form.Item>
        <Form.Item
          label="原始需求"
          required
          validateStatus={errors.original_requirement ? 'error' : ''}
          help={errors.original_requirement?.message}
        >
          <Controller
            name="original_requirement"
            control={control}
            render={({ field }) => (
              <Input.TextArea {...field} placeholder="描述原始需求内容" rows={3} />
            )}
          />
        </Form.Item>
        <Form.Item label="用户业务版本">
          <Controller
            name="user_business_version"
            control={control}
            render={({ field }) => (
              <Input {...field} placeholder="如：V1.2" maxLength={100} />
            )}
          />
        </Form.Item>
        <Form.Item label="需求背景">
          <Controller
            name="background"
            control={control}
            render={({ field }) => (
              <Input.TextArea {...field} placeholder="可选：需求背景说明" rows={2} />
            )}
          />
        </Form.Item>
        <Form.Item label="AI 评审目标">
          <Controller
            name="ai_review_goal"
            control={control}
            render={({ field }) => (
              <Input.TextArea {...field} placeholder="可选：AI 评审的期望目标" rows={2} />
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
