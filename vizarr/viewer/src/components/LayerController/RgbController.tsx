import { ExpandLess, ExpandMore, RestartAlt } from "@mui/icons-material";
import { Divider, Grid, IconButton, Slider, Typography } from "@mui/material";
import React from "react";
import { useLayerState, useSourceData } from "../../hooks";
import { range } from "../../utils";
import ChannelController from "./ChannelController";
import Rfc7Label from "./Rfc7Label";

const SPACE = {
  srgb: { label: "sRGB", note: "Values are sRGB-encoded; shown as stored." },
  "srgb-linear": {
    label: "linear sRGB",
    note: "Values are linear light; shown as stored (this viewer applies no transfer function).",
  },
  unknown: { label: "unknown (as sRGB)", note: "Color space not declared; shown as if sRGB (a guess, not a fact)." },
};

/**
 * RFC-7 `color_image`: one control block for the R, G, B components. Header with the color space
 * (popover: components and biochemical metadata), one shared window for all three components, and
 * the per-channel rows behind an expander.
 */
function RgbController() {
  const [sourceData] = useSourceData();
  const [layer, setLayer] = useLayerState();
  const [showComponents, setShowComponents] = React.useState(false);
  const color = sourceData.rfc7_color;
  if (!color) return null;
  const { channel_axis, names, rfc7 } = sourceData;
  const lp = layer.layerProps;
  // layer channel positions showing each component (selections hold source channel indices)
  const sourceIndex = (i: number) => (Number.isInteger(channel_axis) ? lp.selections[i][channel_axis as number] : 0);
  const shown = range(lp.selections.length).filter((i) => color.components.includes(sourceIndex(i)));
  const first = shown[0];
  const value = first === undefined ? [0, 1] : [...lp.contrastLimits[first]];
  const [min, max] = first === undefined ? [0, 1] : lp.contrastLimitsRange[first];

  const setWindow = (w: [number, number]) =>
    setLayer((prev) => {
      const contrastLimits = [...prev.layerProps.contrastLimits];
      for (const i of shown) contrastLimits[i] = w;
      return { ...prev, layerProps: { ...prev.layerProps, contrastLimits } };
    });
  const space = SPACE[color.color_space];
  const header = `RGB · ${space.label}`;
  const extra = (
    <>
      <Divider style={{ margin: "4px 0", borderColor: "#888" }} />
      <Typography variant="caption" component="div">
        <b>color_image</b> · color_space: <code>{color.color_space}</code>
      </Typography>
      <Typography variant="caption" component="div" style={{ opacity: 0.7 }}>
        {space.note}
      </Typography>
      {color.components.map((c, k) => (
        <Typography key={c} variant="caption" component="div" style={{ fontSize: "0.65em" }}>
          <b>{"RGB"[k]}</b> → {names[c]} <span style={{ fontFamily: "monospace" }}>{rfc7?.[c]?.id}</span>
        </Typography>
      ))}
    </>
  );
  return (
    <div style={{ minWidth: 200 }}>
      <Grid container justifyContent="space-between" wrap="nowrap" alignItems="center">
        <Grid size={{ xs: 10 }}>
          <Rfc7Label
            label={header}
            channel={{ id: "", name: "RGB color image", bio: rfc7?.[color.components[0]]?.bio }}
            extra={extra}
          />
        </Grid>
        <Grid size={{ xs: 2 }}>
          <IconButton size="small" title="Show components" onClick={() => setShowComponents((s) => !s)}>
            {showComponents ? <ExpandLess fontSize="small" /> : <ExpandMore fontSize="small" />}
          </IconButton>
        </Grid>
      </Grid>
      <Divider />
      <Grid container justifyContent="space-between" alignItems="center" wrap="nowrap">
        <Grid size={{ xs: 2 }}>
          <IconButton
            size="small"
            title="Reset to the full range of the data type"
            onClick={() => setWindow([min, max])}
            style={{ padding: 0 }}
          >
            <RestartAlt fontSize="small" />
          </IconButton>
        </Grid>
        <Grid size={{ xs: 10 }}>
          <Slider
            value={value}
            onChange={(_, v) => setWindow(v as [number, number])}
            min={min}
            max={max}
            step={(max - min) / 255}
            size="small"
            title="Shared window for R, G and B"
            style={{ padding: "10px 0px 5px 0px", color: "#ddd" }}
          />
        </Grid>
      </Grid>
      {showComponents && range(lp.selections.length).map((i) => <ChannelController channelIndex={i} key={i} />)}
    </div>
  );
}

export default RgbController;
