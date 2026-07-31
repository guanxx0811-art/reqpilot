import { Layout } from 'antd';
import { Outlet } from 'react-router-dom';
import { SidebarNavigation } from './SidebarNavigation';
import { ProjectContextBar } from './ProjectContextBar';

const { Sider, Content, Header } = Layout;

export function AppShell() {
  return (
    <Layout style={{ height: '100vh', overflow: 'hidden' }}>
      {/* Fixed left sidebar */}
      <Sider
        width={240}
        theme="light"
        style={{
          borderRight: '1px solid var(--rp-normal-border)',
          height: '100vh',
          position: 'fixed',
          left: 0,
          top: 0,
          bottom: 0,
          overflowY: 'auto',
          overflowX: 'hidden',
          zIndex: 10,
        }}
      >
        <SidebarNavigation />
      </Sider>

      {/* Main content area */}
      <Layout style={{ marginLeft: 240, height: '100vh' }}>
        {/* Top project context bar */}
        <Header
          style={{
            height: 60,
            lineHeight: '60px',
            padding: 0,
            backgroundColor: '#FFFFFF',
            borderBottom: '1px solid var(--rp-normal-border)',
          }}
        >
          <ProjectContextBar />
        </Header>

        {/* Scrollable content */}
        <Content
          style={{
            padding: 24,
            overflowY: 'auto',
            overflowX: 'hidden',
            height: 'calc(100vh - 60px)',
            backgroundColor: 'var(--rp-page-bg)',
          }}
        >
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
}
