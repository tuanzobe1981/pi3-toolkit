/* Synthetic offline raster for the bundled test only. GPL-3.0-only. */
#include <cups/raster.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
int main(int argc,char **argv){
    if(argc!=2) return 1;
    cups_page_header2_t p={0};
    strcpy(p.MediaType,"A4");
    strcpy(p.cupsPageSizeName,"A4");
    p.HWResolution[0]=p.HWResolution[1]=600;
    p.PageSize[0]=595;
    p.PageSize[1]=842;
    p.cupsWidth=4720;
    p.cupsHeight=6780;
    p.cupsBitsPerColor=p.cupsBitsPerPixel=1;
    p.cupsNumColors=1;
    p.cupsBytesPerLine=p.cupsWidth/8;
    p.cupsColorOrder=CUPS_ORDER_CHUNKED;
    p.cupsColorSpace=CUPS_CSPACE_K;
    p.cupsRowCount=atoi(argv[1]);
    p.cupsRowFeed=592;
    cups_raster_t *r=cupsRasterOpen(1,CUPS_RASTER_WRITE_COMPRESSED);
    if(!r || !cupsRasterWriteHeader2(r,&p)) return 2;
    uint8_t row[590];
    for(unsigned y=0;y<p.cupsHeight;y++){
        for(unsigned x=0;x<sizeof(row);x++) row[x]=((x+y/8)%23==0)?0x66:0;
        if(cupsRasterWritePixels(r,row,sizeof(row))!=sizeof(row)) return 3;
    }
    cupsRasterClose(r);
    return 0;
}
