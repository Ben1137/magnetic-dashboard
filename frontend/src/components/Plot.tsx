// react-plotly.js bound to the minified Plotly bundle (keeps the build ~1/3 the size).
import Plotly from "plotly.js-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";

const Plot = createPlotlyComponent(Plotly);
export default Plot;
