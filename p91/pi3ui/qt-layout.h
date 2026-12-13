#pragma once
// Mask sheets. A little extra space is reserved for the luminous outer edge.
namespace qt_layout {
struct Band { int x, y, w, h, frames; };
constexpr Band symbol={133,31,214,141,49};
constexpr Band name={82,172,316,56,59};
constexpr int frameMs=50, cycleFrames=120;
constexpr int size(const Band& b){return b.w*b.h;}
static_assert(symbol.y+symbol.h==name.y && name.y+name.h<250,"Keep the controls outside the shader");
}
