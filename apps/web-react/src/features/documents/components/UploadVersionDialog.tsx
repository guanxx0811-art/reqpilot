import { useState } from 'react';
import { Modal, Upload, App } from 'antd';
import { InboxOutlined } from '@ant-design/icons';
import type { UploadFile } from 'antd';
import { useUploadVersion } from '../hooks';

const { Dragger } = Upload;

interface UploadVersionDialogProps {
  projectId: string;
  documentId: string;
  documentTitle: string;
  open: boolean;
  onClose: () => void;
}

export function UploadVersionDialog({
  projectId,
  documentId,
  documentTitle,
  open,
  onClose,
}: UploadVersionDialogProps) {
  const { message } = App.useApp();
  const uploadMutation = useUploadVersion(projectId);
  const [fileList, setFileList] = useState<UploadFile[]>([]);

  const handleUpload = async () => {
    if (fileList.length === 0) return;
    const file = fileList[0].originFileObj as File;
    if (!file) return;

    try {
      const result = await uploadMutation.mutateAsync({ documentId, file });
      message.success(`文件上传成功，版本 ${result.version_number}`);
      setFileList([]);
      onClose();
    } catch {
      message.error('文件上传失败，请重试');
    }
  };

  return (
    <Modal
      title={`上传文件 — ${documentTitle}`}
      open={open}
      onCancel={() => {
        setFileList([]);
        onClose();
      }}
      onOk={handleUpload}
      confirmLoading={uploadMutation.isPending}
      okText="上传"
      cancelText="取消"
      width={520}
      destroyOnClose
    >
      <Dragger
        fileList={fileList}
        onChange={({ fileList: fl }) => setFileList(fl)}
        beforeUpload={() => false}
        maxCount={1}
        accept=".pdf,.docx,.pptx,.xlsx,.txt,.md"
        style={{ marginTop: 16 }}
      >
        <p className="ant-upload-drag-icon">
          <InboxOutlined />
        </p>
        <p className="ant-upload-text">点击或拖拽文件到此区域</p>
        <p className="ant-upload-hint">
          支持 PDF、DOCX、PPTX、XLSX、TXT、MD 格式
        </p>
      </Dragger>
    </Modal>
  );
}
