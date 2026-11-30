uniform sampler2D tex;
uniform float width;
uniform float height;
uniform float tex_width;
uniform float tex_height;
uniform float x;
uniform float y;
uniform float w;
uniform float h;
uniform float radius;

void effect_main() {
    vec2 texSize = vec2(tex_width, tex_height);
    vec2 px = cogl_tex_coord_in[0].xy * texSize - (texSize - vec2(width, height) - 1.0);
    vec2 halfSize = vec2(w, h) * 0.5;
    float r = min(radius, min(halfSize.x, halfSize.y));
    vec2 q = abs(px - vec2(x, y) - halfSize) - halfSize + r;
    float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
    cogl_color_out = texture2D(tex, cogl_tex_coord_in[0].xy) * cogl_color_in * clamp(0.5 - d, 0.0, 1.0);
}
