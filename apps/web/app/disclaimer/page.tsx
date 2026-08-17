export default function DisclaimerPage() {
  return (
    <div>
      <header className="page-header">
        <div>
          <h1 className="page-header__title">免责声明</h1>
        </div>
      </header>
      <div className="disclaimer">
        <p>
          本平台输出的评分、估值情景、风险提示与文字叙述仅供研究与学习使用，
          <strong>不构成任何投资建议、要约或承诺</strong>。
        </p>
        <p>
          系统遵循「数据驱动、数学归程序、AI 只解释」原则；缺数时会降级并标注
          insufficient_data，但外部数据源仍可能存在错误或滞后。
        </p>
        <p>用户应独立判断并自行承担投资决策后果。禁止将平台结论理解为「买入 / 强烈推荐」等荐股表述。</p>
      </div>
    </div>
  );
}
