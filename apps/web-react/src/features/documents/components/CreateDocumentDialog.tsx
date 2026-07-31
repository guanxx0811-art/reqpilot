import { Modal, Form, Input, App } from 'antd';
import { useForm, Controller } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { createDocumentSchema } from '../schemas';
import type { CreateDocumentInput } from '../schemas';
import { useCreateDocument } from '../hooks';

interface CreateDocumentDialogProps {
  projectId: string;
  open: boolean;
  onClose: () => void;
}

export function CreateDocumentDialog({ projectId, open, onClose }: CreateDocumentDialogProps) {
  const { message } = App.useApp();
  const createMutation = useCreateDocument(projectId);

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<CreateDocumentInput>({
    resolver: zodResolver(createDocumentSchema),
    defaultValues: { title: '', description: '' },
  });

  const onSubmit = async (data: CreateDocumentInput) => {
    try {
      const doc = await createMutation.mutateAsync(data);
      message.success(`文档「${doc.title}」创建成功`);
      reset();
      onClose();
    } catch {
      message.error('创建文档失败，请重试');
    }
  };

  return (
    <Modal
      title="新建文档"
      open={open}
      onCancel={() => {
        reset();
        onClose();
      }}
      onOk={handleSubmit(onSubmit)}
      confirmLoading={createMutation.isPending}
      okText="创建"
      cancelText="取消"
      width={480}
      destroyOnClose
    >
      <Form layout="vertical" style={{ marginTop: 16 }}>
        <Form.Item
          label="文档名称"
          required
          validateStatus={errors.title ? 'error' : ''}
          help={errors.title?.message}
        >
          <Controller
            name="title"
            control={control}
            render={({ field }) => (
              <Input {...field} placeholder="输入文档名称" maxLength={200} />
            )}
          />
        </Form.Item>
        <Form.Item
          label="描述"
          validateStatus={errors.description ? 'error' : ''}
          help={errors.description?.message}
        >
          <Controller
            name="description"
            control={control}
            render={({ field }) => (
              <Input.TextArea
                {...field}
                placeholder="可选：简短描述文档内容"
                rows={2}
                maxLength={2000}
              />
            )}
          />
        </Form.Item>
      </Form>
    </Modal>
  );
}
