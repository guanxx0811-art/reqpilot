import { Card, Row, Col, Table, Tag, Alert, Descriptions, Statistic } from 'antd';
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  ExperimentOutlined,
} from '@ant-design/icons';
import { useEvaluationBaseline } from '../hooks';
import { PageHeader } from '@/components/PageHeader';
import { LoadingState } from '@/components/LoadingState';
import { ErrorState } from '@/components/ErrorState';
import type { EvalCaseResult } from '../schemas';
import dayjs from 'dayjs';

function formatPercent(v: number): string {
  return `${(v * 100).toFixed(1)}%`;
}

export function EvaluationDashboardPage() {
  const { data: baseline, isLoading, isError, error, refetch } = useEvaluationBaseline();

  if (isError) {
    return (
      <>
        <PageHeader title="评估看板" description="Phase 7 确定性基线评估" />
        <ErrorState
          message={error instanceof Error ? error.message : '无法加载评估数据'}
          onRetry={() => refetch()}
        />
      </>
    );
  }

  if (isLoading) {
    return (
      <>
        <PageHeader title="评估看板" description="Phase 7 确定性基线评估" />
        <LoadingState tip="加载评估数据…" />
      </>
    );
  }

  if (!baseline) {
    return (
      <>
        <PageHeader title="评估看板" description="Phase 7 确定性基线评估" />
        <ErrorState message="评估数据不可用" />
      </>
    );
  }

  const m = baseline.aggregate_metrics;

  const caseColumns = [
    {
      title: 'Case ID',
      dataIndex: 'case_id',
      key: 'case_id',
      width: 240,
      ellipsis: true,
    },
    {
      title: 'Schema',
      dataIndex: 'schema_valid',
      key: 'schema_valid',
      width: 80,
      render: (v: boolean) =>
        v ? (
          <Tag icon={<CheckCircleOutlined />} color="success">通过</Tag>
        ) : (
          <Tag icon={<CloseCircleOutlined />} color="error">失败</Tag>
        ),
    },
    {
      title: '引用完整度',
      dataIndex: 'citation_completeness',
      key: 'citation_completeness',
      width: 110,
      render: (v: number) => formatPercent(v),
    },
    {
      title: '类别匹配',
      dataIndex: 'category_match',
      key: 'category_match',
      width: 90,
      render: (v: boolean) =>
        v ? <Tag color="success">是</Tag> : <Tag color="error">否</Tag>,
    },
    {
      title: '字段完整度',
      dataIndex: 'required_field_completeness',
      key: 'required_field_completeness',
      width: 110,
      render: (v: number) => formatPercent(v),
    },
    {
      title: '人工决策匹配',
      dataIndex: 'human_decision_match',
      key: 'human_decision_match',
      width: 110,
      render: (v: boolean | null) => {
        if (v === null) return <Tag>无数据</Tag>;
        return v ? <Tag color="success">匹配</Tag> : <Tag color="error">不匹配</Tag>;
      },
    },
    {
      title: '全部正确',
      dataIndex: 'all_correct',
      key: 'all_correct',
      width: 90,
      render: (v: boolean) =>
        v ? <Tag color="success">是</Tag> : <Tag color="error">否</Tag>,
    },
    {
      title: '来源',
      dataIndex: 'prediction_source',
      key: 'prediction_source',
      width: 100,
    },
  ];

  return (
    <div style={{ maxWidth: 1720, margin: '0 auto', width: '100%' }}>
      <PageHeader title="评估看板" description="Phase 7 确定性基线评估" />

      {!baseline.real_model_used && (
        <Alert
          message="确定性基线评估"
          description={`当前为确定性基线（deterministic baseline），非真实模型评估结果。Dataset: ${baseline.dataset_version}`}
          type="info"
          showIcon
          icon={<ExperimentOutlined />}
          style={{ marginBottom: 20 }}
        />
      )}

      {/* Overview */}
      <Descriptions
        bordered
        size="small"
        column={{ xs: 1, sm: 2, md: 3 }}
        style={{ marginBottom: 20 }}
      >
        <Descriptions.Item label="数据集版本">{baseline.dataset_version}</Descriptions.Item>
        <Descriptions.Item label="生成时间">
          {dayjs(baseline.generated_at).format('YYYY-MM-DD HH:mm')}
        </Descriptions.Item>
        <Descriptions.Item label="模型模式">
          {baseline.real_model_used ? '真实模型' : '确定性基线'}
        </Descriptions.Item>
        <Descriptions.Item label="总案例数">{baseline.total_cases}</Descriptions.Item>
        <Descriptions.Item label="已执行">{baseline.executed_cases}</Descriptions.Item>
        <Descriptions.Item label="失败数">{baseline.failed_cases}</Descriptions.Item>
        {baseline.recommendation && (
          <Descriptions.Item label="建议" span={3}>
            {baseline.recommendation}
          </Descriptions.Item>
        )}
      </Descriptions>

      {/* Aggregate Metrics */}
      <h3 style={{ color: 'var(--rp-title)', fontWeight: 600, marginBottom: 12, fontSize: 16 }}>
        综合指标
      </h3>
      <Row gutter={[16, 16]} style={{ marginBottom: 20 }}>
        <Col xs={12} sm={8} md={4}>
          <Card size="small">
            <Statistic
              title="整体正确率"
              value={formatPercent(m.all_correct_rate)}
            />
          </Card>
        </Col>
        <Col xs={12} sm={8} md={4}>
          <Card size="small">
            <Statistic
              title="引用完整度"
              value={formatPercent(m.avg_citation_completeness)}
            />
          </Card>
        </Col>
        <Col xs={12} sm={8} md={4}>
          <Card size="small">
            <Statistic
              title="字段完整度"
              value={formatPercent(m.avg_field_completeness)}
            />
          </Card>
        </Col>
        <Col xs={12} sm={8} md={4}>
          <Card size="small">
            <Statistic
              title="类别匹配率"
              value={formatPercent(m.category_match_rate)}
            />
          </Card>
        </Col>
        <Col xs={12} sm={8} md={4}>
          <Card size="small">
            <Statistic
              title="Schema 合规率"
              value={formatPercent(m.schema_valid_rate)}
            />
          </Card>
        </Col>
        <Col xs={12} sm={8} md={4}>
          <Card size="small">
            <Statistic
              title="人工决策匹配率"
              value={formatPercent(m.human_decision_match_rate)}
            />
          </Card>
        </Col>
      </Row>

      {/* Per-Case Results */}
      <h3 style={{ color: 'var(--rp-title)', fontWeight: 600, marginBottom: 12, fontSize: 16 }}>
        逐案例结果（{baseline.per_case_results.length} 个）
      </h3>
      <Table
        dataSource={baseline.per_case_results as EvalCaseResult[]}
        columns={caseColumns}
        rowKey="case_id"
        size="small"
        pagination={{ pageSize: 20, showSizeChanger: true, showTotal: (t) => `共 ${t} 个案例` }}
        scroll={{ x: 900 }}
      />
    </div>
  );
}
