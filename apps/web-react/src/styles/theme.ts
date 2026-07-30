import type { ThemeConfig } from 'antd';

export const themeConfig: ThemeConfig = {
  token: {
    colorPrimary: '#7F56D9',
    colorSuccess: '#17B26A',
    colorWarning: '#F79009',
    colorError: '#F04438',
    colorInfo: '#7F56D9',
    colorTextBase: '#101828',
    colorBgBase: '#FFFFFF',
    colorBgContainer: '#FFFFFF',
    colorBgLayout: '#FAFAFC',
    colorBorder: '#EAECF0',
    borderRadius: 8,
    fontFamily:
      "'Inter', 'PingFang SC', 'Microsoft YaHei', system-ui, -apple-system, sans-serif",
    fontSize: 14,
    colorLink: '#6941C6',
  },
  components: {
    Layout: {
      siderBg: '#FFFFFF',
      triggerBg: '#FFFFFF',
      triggerColor: '#344054',
    },
    Menu: {
      itemBg: 'transparent',
      subMenuItemBg: 'transparent',
      itemSelectedBg: '#F4EBFF',
      itemSelectedColor: '#7F56D9',
      itemHoverBg: '#F9F5FF',
      itemHoverColor: '#7F56D9',
      itemActiveBg: '#F4EBFF',
      itemColor: '#344054',
      itemHeight: 40,
    },
    Button: {
      primaryShadow: 'none',
      defaultShadow: 'none',
      dangerShadow: 'none',
    },
    Card: {
      paddingLG: 20,
      borderRadiusLG: 10,
    },
    Table: {
      headerBg: '#FAFAFC',
      headerColor: '#667085',
    },
    Input: {
      activeBorderColor: '#7F56D9',
      hoverBorderColor: '#E9D7FE',
    },
    Select: {
      optionSelectedBg: '#F4EBFF',
      optionSelectedColor: '#7F56D9',
    },
    Tag: {
      borderRadiusSM: 6,
    },
  },
};
