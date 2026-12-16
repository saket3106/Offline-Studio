import React from 'react';
import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {FolderOffer} from './folderOffer.jsx';
afterEach(cleanup);
const show=(answers={})=>{
  const calls=[],props={text:'rename all photos in my folder',onStart:vi.fn(),onAnswer:vi.fn(),onClose:vi.fn(),request:async(name,...args)=>{calls.push([name,...args]);return answers[name]}};
  render(<FolderOffer {...props}/>);return {calls,props};
};
describe('the offer to choose a folder',()=>{
  it('starts only after the exact folder was shown and allowed',async()=>{
    const {calls,props}=show({pickAgentWorkspace:{ok:true,selectedWorkspace:'D:\\Photos',requiresAuthorization:true},authorizeAgentWorkspace:{ok:true,workspace:'D:\\Photos'}});
    fireEvent.click(screen.getByText('Choose folder'));
    expect(await screen.findByText('D:\\Photos')).toBeTruthy();expect(props.onStart).not.toHaveBeenCalled();expect(calls).toHaveLength(1);
    fireEvent.click(screen.getByText('Allow and start'));await waitFor(()=>expect(props.onStart).toHaveBeenCalledWith('D:\\Photos'));
    expect(calls[1]).toEqual(['authorizeAgentWorkspace','D:\\Photos']);
  });
  it('says why a folder cannot be used, and a cancelled picker changes nothing',async()=>{
    const {props}=show({pickAgentWorkspace:{ok:true,selectedWorkspace:'C:\\Windows'},authorizeAgentWorkspace:{ok:false,error:'This folder is protected.'}});
    fireEvent.click(screen.getByText('Choose folder'));fireEvent.click(await screen.findByText('Allow and start'));
    expect(await screen.findByText('This folder is protected.')).toBeTruthy();expect(props.onStart).not.toHaveBeenCalled();
    cleanup();show({pickAgentWorkspace:{ok:false,cancelled:true}});fireEvent.click(screen.getByText('Choose folder'));
    await waitFor(()=>expect(screen.getByText('Choose folder').disabled).toBe(false));expect(screen.queryByRole('alert')).toBeNull();
  });
  it('answers here, or gives the message back',()=>{
    const {props}=show();fireEvent.click(screen.getByText('Answer here'));expect(props.onAnswer).toHaveBeenCalled();
    fireEvent.click(screen.getByLabelText('Close and keep my message'));expect(props.onClose).toHaveBeenCalled();
  });
});
